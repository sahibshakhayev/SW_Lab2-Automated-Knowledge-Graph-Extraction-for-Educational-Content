import time
import uuid
import jwt
import pytest
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse, parse_qs
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric import rsa

from main import app
from app.routers import lti as lti_router

# Ephemeral RSA keypair simulating Moodle's signing keys
_TEST_MOOODLE_PRIV = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_TEST_MOODLE_JWK = jwt.algorithms.RSAAlgorithm.to_jwk(_TEST_MOOODLE_PRIV.public_key(), as_dict=True)
_TEST_MOODLE_JWK.update({"kid": "moodle-test-kid-1", "alg": "RS256", "use": "sig"})


@pytest.fixture
def client():
    mock_gs = MagicMock()
    mock_gs.get_or_create_lti_course.return_value = {
        "id": "course-lti-ai-101",
        "code": "IP-18cAI",
        "title": "Principles of Artificial Intelligence",
    }
    app.state.graph_service = mock_gs
    lti_router._OIDC_STATE_STORE.clear()
    with TestClient(app) as c:
        yield c


def _build_signed_lti_jwt(nonce: str, roles: list[str], audience: str = None, user_name: str = "Sahib Shakhayev") -> str:
    now = int(time.time())
    payload = {
        "iss": "http://localhost:8080",
        "sub": "user_42",
        "aud": audience or lti_router.LTI_CLIENT_ID,
        "iat": now,
        "exp": now + 300,
        "nonce": nonce,
        "name": user_name,
        "https://purl.imsglobal.org/spec/lti/claim/message_type": "LtiResourceLinkRequest",
        "https://purl.imsglobal.org/spec/lti/claim/version": "1.3.0",
        "https://purl.imsglobal.org/spec/lti/claim/roles": roles,
        "https://purl.imsglobal.org/spec/lti/claim/context": {
            "id": "moodle_ctx_99",
            "label": "IP-18cAI",
            "title": "Principles of Artificial Intelligence",
        },
    }
    return jwt.encode(payload, _TEST_MOOODLE_PRIV, algorithm="RS256", headers={"kid": "moodle-test-kid-1"})


def test_tool_jwks_endpoint_returns_valid_rsa_key(client):
    res = client.get("/api/v1/lti/jwks")
    assert res.status_code == 200
    body = res.json()
    assert "keys" in body and len(body["keys"]) == 1
    jwk = body["keys"][0]
    assert jwk["kty"] == "RSA"
    assert jwk["alg"] == "RS256"
    assert "n" in jwk and "e" in jwk


def test_oidc_login_rejects_missing_login_hint(client):
    res = client.post("/api/v1/lti/login", data={"iss": "http://localhost:8080"}, follow_redirects=False)
    assert res.status_code == 400
    assert "login_hint" in res.json()["detail"]


def test_oidc_login_generates_state_and_redirects_to_moodle_auth(client):
    res = client.post(
        "/api/v1/lti/login",
        data={
            "iss": "http://localhost:8080",
            "login_hint": "admin_user_hint",
            "lti_message_hint": "activity_12",
            "client_id": lti_router.LTI_CLIENT_ID,
        },
        follow_redirects=False,
    )
    assert res.status_code == 302
    redirect_url = urlparse(res.headers["location"])
    qs = parse_qs(redirect_url.query)
    assert qs["response_type"] == ["id_token"]
    assert qs["response_mode"] == ["form_post"]
    assert qs["login_hint"] == ["admin_user_hint"]
    state = qs["state"][0]
    assert state in lti_router._OIDC_STATE_STORE
    assert lti_router._OIDC_STATE_STORE[state]["nonce"] == qs["nonce"][0]


@patch("app.routers.lti.requests.get")
def test_lti_launch_instructor_role_provisions_lecturer_mode(mock_get, client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"keys": [_TEST_MOODLE_JWK]}
    mock_resp.raise_for_status.return_value = None
    mock_get.return_value = mock_resp

    state = uuid.uuid4().hex
    nonce = uuid.uuid4().hex
    lti_router._OIDC_STATE_STORE[state] = {"nonce": nonce, "iss": "http://localhost:8080", "created_at": time.time()}

    token = _build_signed_lti_jwt(
        nonce=nonce,
        roles=["http://purl.imsglobal.org/vocab/lis/v2/membership#Instructor"],
        user_name="Dr. Lecturer",
    )
    res = client.post("/api/v1/lti/launch", data={"id_token": token, "state": state}, follow_redirects=False)
    assert res.status_code == 302
    qs = parse_qs(urlparse(res.headers["location"]).query)
    assert qs["course_id"] == ["course-lti-ai-101"]
    assert qs["lti_role"] == ["lecturer"]
    assert qs["user"] == ["Dr. Lecturer"]


@patch("app.routers.lti.requests.get")
def test_lti_launch_site_admin_enrolled_as_learner_resolves_to_student(mock_get, client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"keys": [_TEST_MOODLE_JWK]}
    mock_resp.raise_for_status.return_value = None
    mock_get.return_value = mock_resp

    state = uuid.uuid4().hex
    nonce = uuid.uuid4().hex
    lti_router._OIDC_STATE_STORE[state] = {"nonce": nonce, "iss": "http://localhost:8080", "created_at": time.time()}

    # Moodle includes system/person#Administrator alongside membership#Learner for admins enrolled as students
    token = _build_signed_lti_jwt(
        nonce=nonce,
        roles=[
            "http://purl.imsglobal.org/vocab/lis/v2/system/person#Administrator",
            "http://purl.imsglobal.org/vocab/lis/v2/membership#Learner",
        ],
        user_name="Sahib Shakhayev",
    )
    res = client.post("/api/v1/lti/launch", data={"id_token": token, "state": state}, follow_redirects=False)
    assert res.status_code == 302
    qs = parse_qs(urlparse(res.headers["location"]).query)
    assert qs["lti_role"] == ["student"]


@patch("app.routers.lti.requests.get")
def test_lti_launch_rejects_replayed_state_and_bad_nonce(mock_get, client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"keys": [_TEST_MOODLE_JWK]}
    mock_resp.raise_for_status.return_value = None
    mock_get.return_value = mock_resp

    state = uuid.uuid4().hex
    lti_router._OIDC_STATE_STORE[state] = {"nonce": "expected_nonce", "iss": "http://localhost:8080", "created_at": time.time()}
    bad_token = _build_signed_lti_jwt(
        nonce="tampered_nonce",
        roles=["http://purl.imsglobal.org/vocab/lis/v2/membership#Learner"],
    )

    res = client.post("/api/v1/lti/launch", data={"id_token": bad_token, "state": state}, follow_redirects=False)
    assert res.status_code == 401
    assert "nonce mismatch" in res.json()["detail"].lower()

    # Replaying the consumed state must also fail
    replay = client.post("/api/v1/lti/launch", data={"id_token": bad_token, "state": state}, follow_redirects=False)
    assert replay.status_code == 401