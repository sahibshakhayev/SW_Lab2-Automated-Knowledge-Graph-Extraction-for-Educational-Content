from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@patch("main.graph_service.persist_course_extraction")
@patch("main.graph_service.get_existing_concepts")
@patch("main.normalizer.normalize_graph")
@patch("main.llm_service.extract_graph_from_chunks")
def test_extract_course_graph_success(
    mock_llm,
    mock_normalize,
    mock_existing,
    mock_persist,
    sample_pdf_stream,
):
    mock_llm.return_value = MagicMock(concepts=[], relationships=[])
    mock_existing.return_value = []
    mock_normalize.return_value = (
        [],
        [],
        {
            "raw_concept_count": 3,
            "normalized_concept_count": 2,
            "concepts_reduced": 1,
            "raw_relationship_count": 2,
            "normalized_relationship_count": 1,
            "merged_clusters": [],
        },
    )
    mock_persist.return_value = {
        "concepts": [{"concept_id": "search", "name": "State Space Search"}],
        "relationships": [],
        "topology_check": {
            "is_dag": True,
            "cycle_count": 0,
            "cycles": [],
            "cycle_edges": [],
        },
    }

    files = {"file": ("test_lecture.pdf", sample_pdf_stream, "application/pdf")}
    response = client.post(
        "/api/v1/courses/course-test-1/extract",
        files=files,
        data={"append_mode": "true"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "graph" in data
    assert "comparative_analytics" in data
    assert data["topology_check"]["is_dag"] is True
    mock_persist.assert_called_once()

def test_extract_course_graph_invalid_extension():
    files = {"file": ("test_file.txt", b"Hello world", "text/plain")}
    response = client.post(
        "/api/v1/courses/course-test-1/extract",
        files=files,
        data={"append_mode": "true"},
    )
    assert response.status_code == 400


@patch("main.graph_service.compute_connectivity_metrics")
def test_course_connectivity_endpoint(mock_connectivity):
    mock_connectivity.return_value = {
        "total_nodes": 62,
        "total_edges": 80,
        "connected_components": 1,
        "largest_component_size": 62,
        "largest_component_pct": 100.0,
        "isolated_nodes_count": 0,
    }
    response = client.get("/api/v1/courses/course-test-1/connectivity")
    assert response.status_code == 200
    assert response.json()["largest_component_pct"] == 100.0


@patch("main.graph_service.compute_ablation_benchmark")
def test_course_ablation_endpoint(mock_ablation):
    mock_ablation.return_value = {
        "is_verified_gold_standard": True,
        "counts": {
            "raw_nodes": 74,
            "auto_nodes": 62,
            "gold_nodes": 62,
            "curation_effort_saved_pct": 78.5,
        },
        "stage1_raw_vs_gold": {"graph_edit_distance": 28},
        "stage2_normalized_vs_gold": {"graph_edit_distance": 6},
    }
    response = client.get("/api/v1/courses/course-test-1/evaluation/ablation")
    assert response.status_code == 200
    assert response.json()["is_verified_gold_standard"] is True