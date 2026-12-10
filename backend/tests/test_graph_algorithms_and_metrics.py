from collections import deque
from unittest.mock import MagicMock
from app.services.graph_service import GraphService


def _kahn_topological_sort(nodes: list[str], edges: list[tuple[str, str]]) -> list[str]:
    in_degree = {n: 0 for n in nodes}
    adj = {n: [] for n in nodes}
    for u, v in edges:
        adj[u].append(v)
        in_degree[v] += 1

    queue = deque([n for n, deg in in_degree.items() if deg == 0])
    order = []
    while queue:
        curr = queue.popleft()
        order.append(curr)
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)
    return order


def test_slide_order_cycle_breaking_produces_valid_dag():
    # Concept A introduced on Slide 2, Concept B on Slide 8, with a bidirectional LLM loop
    slide_index = {"concept_a": 2, "concept_b": 8, "concept_c": 14}
    raw_edges = [
        ("concept_a", "concept_b"),  # Forward pedagogical flow (2 -> 8): keep
        ("concept_b", "concept_a"),  # Backward cycle (8 -> 2): prune
        ("concept_b", "concept_c"),  # Forward flow (8 -> 14): keep
        ("concept_c", "concept_a"),  # Backward cycle (14 -> 2): prune
    ]

    pruned_edges = [
        (u, v) for (u, v) in raw_edges if slide_index.get(u, 0) <= slide_index.get(v, 0)
    ]
    assert pruned_edges == [("concept_a", "concept_b"), ("concept_b", "concept_c")]

    topo_order = _kahn_topological_sort(list(slide_index.keys()), pruned_edges)
    assert topo_order == ["concept_a", "concept_b", "concept_c"]


def test_connectivity_metrics_detects_components_and_isolated_nodes():
    gs = GraphService.__new__(GraphService)
    gs.get_course_graph = MagicMock(
        return_value={
            "concepts": [
                {"concept_id": "search"},
                {"concept_id": "bfs"},
                {"concept_id": "dfs"},
                {"concept_id": "mdp"},
                {"concept_id": "q_learning"},
                {"concept_id": "orphan_topic"},
            ],
            "relationships": [
                {"source_concept_id": "search", "target_concept_id": "bfs"},
                {"source_concept_id": "search", "target_concept_id": "dfs"},
                {"source_concept_id": "mdp", "target_concept_id": "q_learning"},
            ],
        }
    )

    metrics = gs.compute_connectivity_metrics("course-1")
    assert metrics["total_nodes"] == 6
    assert metrics["connected_components"] == 3  # {search, bfs, dfs}, {mdp, q_learning}, {orphan_topic}
    assert metrics["largest_component_size"] == 3
    assert metrics["largest_component_pct"] == 50.0
    assert metrics["isolated_nodes_count"] == 1


def test_precision_recall_f1_and_ged_calculation():
    gold_nodes = {"n1", "n2", "n3", "n4"}
    stage2_nodes = {"n1", "n2", "n3", "n4", "n5"}  # 1 extra unmerged node

    tp = len(gold_nodes & stage2_nodes)
    precision = tp / len(stage2_nodes)
    recall = tp / len(gold_nodes)
    f1 = 2 * precision * recall / (precision + recall)
    ged = len(stage2_nodes - gold_nodes) + len(gold_nodes - stage2_nodes)

    assert round(precision * 100, 1) == 80.0
    assert round(recall * 100, 1) == 100.0
    assert round(f1 * 100, 1) == 88.9
    assert ged == 1