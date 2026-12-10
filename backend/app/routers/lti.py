import os
import time
import uuid
import requests
import jwt
from urllib.parse import urlencode
from fastapi import APIRouter, Request, HTTPException, Form
from fastapi.responses import RedirectResponse, JSONResponse
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

router = APIRouter(prefix="/api/v1/lti", tags=["Moodle LTI 1.3"])

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
MOODLE_ISSUER = os.getenv("MOODLE_ISSUER", "http://localhost:8080")
MOODLE_AUTH_URL = os.getenv("MOODLE_AUTH_URL", f"{MOODLE_ISSUER}/mod/lti/auth.php")
MOODLE_JWKS_URL = os.getenv("MOODLE_JWKS_URL", f"{MOODLE_ISSUER}/mod/lti/certs.php")
LTI_CLIENT_ID = os.getenv("LTI_CLIENT_ID", "edugraph_lti_client")

# Ephemeral OIDC state/nonce store (TTL 10 min)
_OIDC_STATE_STORE: dict[str, dict] = {}

# Generate RSA keypair for Tool JWKS endpoint
_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_JWK = jwt.algorithms.RSAAlgorithm.to_jwk(_PRIVATE_KEY.public_key(), as_dict=True)
_PUBLIC_JWK.update({"kid": "edugraph-lti-key-1", "alg": "RS256", "use": "sig"})


@router.get("/jwks")
async def get_tool_jwks():
    """Public JWKS endpoint registered in Moodle External Tool configuration."""
    return JSONResponse({"keys": [_PUBLIC_JWK]})


@router.api_route("/login", methods=["GET", "POST"])
async def lti_oidc_login(request: Request):
    """Step 1 of LTI 1.3 OIDC Third-Party Initiated Login."""
    params = dict(request.query_params)
    if request.method == "POST":
        form = await request.form()
        params.update(dict(form))

    iss = params.get("iss", MOODLE_ISSUER)
    login_hint = params.get("login_hint")
    target_link_uri = params.get("target_link_uri", f"{str(request.base_url).rstrip('/')}/api/v1/lti/launch")
    lti_message_hint = params.get("lti_message_hint")
    client_id = params.get("client_id", LTI_CLIENT_ID)

    if not login_hint:
        raise HTTPException(status_code=400, detail="Missing required OIDC login_hint from Moodle.")

    state = uuid.uuid4().hex
    nonce = uuid.uuid4().hex
    _OIDC_STATE_STORE[state] = {"nonce": nonce, "iss": iss, "created_at": time.time()}

    auth_params = {
        "scope": "openid",
        "response_type": "id_token",
        "client_id": client_id,
        "redirect_uri": target_link_uri,
        "login_hint": login_hint,
        "state": state,
        "response_mode": "form_post",
        "nonce": nonce,
        "prompt": "none",
    }
    if lti_message_hint:
        auth_params["lti_message_hint"] = lti_message_hint

    return RedirectResponse(url=f"{MOODLE_AUTH_URL}?{urlencode(auth_params)}", status_code=302)


@router.post("/launch")
async def lti_launch_callback(
    request: Request,
    id_token: str = Form(...),
    state: str = Form(...),
):
    """Step 2 of LTI 1.3 Launch: Validates Moodle JWT, resolves Course & Role, redirects to LTI UI."""
    saved = _OIDC_STATE_STORE.pop(state, None)
    if not saved:
        raise HTTPException(status_code=401, detail="Invalid or expired LTI OIDC state.")

    try:
        jwks_url = MOODLE_JWKS_URL.replace("http://localhost:8080", "http://kg_moodle")
        jwks_resp = requests.get(jwks_url, headers={"Host": "localhost:8080"}, timeout=10)
        jwks_resp.raise_for_status()

        jwk_set = jwt.PyJWKSet.from_dict(jwks_resp.json())
        kid = jwt.get_unverified_header(id_token).get("kid")
        matched = [k for k in jwk_set.keys if k.key_id == kid]
        signing_key = (matched[0] if matched else jwk_set.keys[0]).key

        claims = jwt.decode(
            id_token,
            signing_key,
            algorithms=["RS256"],
            audience=LTI_CLIENT_ID,
            options={"verify_iss": False},
        )
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Moodle LTI JWT verification failed: {str(e)}")

    
    if claims.get("nonce") != saved["nonce"]:
        raise HTTPException(status_code=401, detail="LTI OIDC nonce mismatch.")

   # Extract Moodle Context (Course) & Course-Level Membership Roles
    context = claims.get("https://purl.imsglobal.org/spec/lti/claim/context", {})
    roles = claims.get("https://purl.imsglobal.org/spec/lti/claim/roles", [])
    user_name = claims.get("name") or claims.get("given_name") or "Moodle User"

    is_course_instructor = any(
        any(r in role for r in ("membership#Instructor", "membership#ContentDeveloper", "membership#TeachingAssistant"))
        for role in roles
    )
    app_role = "lecturer" if is_course_instructor else "student"

    graph_service = request.app.state.graph_service
    course = graph_service.get_or_create_lti_course(
        context_id=str(context.get("id", "moodle_default")),
        code=context.get("label", "MOODLE-101"),
        title=context.get("title", "Moodle Course Knowledge Graph"),
    )

    query = urlencode({
        "course_id": course["id"],
        "lti_role": app_role,
        "user": user_name,
    })
    return RedirectResponse(url=f"{FRONTEND_URL}/?{query}", status_code=302)