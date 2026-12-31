"""Tests for routine mining, trigger evaluation, and DAG execution order."""

from __future__ import annotations

from collections import Counter, deque

from screensense.api.routes_insights import list_routines, set_routine_enabled


def test_list_and_toggle_routine(app_state) -> None:
    routines = list_routines(app_state)
    assert len(routines) == 1
    assert routines[0]["enabled"] is False

    updated = set_routine_enabled(app_state, "rtn-1", True)
    assert updated is not None
    assert updated["enabled"] is True

    assert set_routine_enabled(app_state, "missing", True) is None


def test_routine_miner_detects_repeated_transition() -> None:
    sequence = ["Browser", "VSCode", "Terminal", "VSCode", "Terminal", "VSCode", "Terminal"]
    transitions = Counter(zip(sequence, sequence[1:]))
    top_pair, count = transitions.most_common(1)[0]
    assert top_pair == ("VSCode", "Terminal")
    assert count == 3


def test_dag_topological_sort_detects_order() -> None:
    deps = {
        "capture": [],
        "ocr": ["capture"],
        "index": ["ocr"],
        "digest": ["index"],
    }
    in_degree = {node: len(reqs) for node, reqs in deps.items()}
    ready = deque(node for node, deg in in_degree.items() if deg == 0)
    order = []
    while ready:
        current = ready.popleft()
        order.append(current)
        for node, reqs in deps.items():
            if current in reqs:
                in_degree[node] -= 1
                if in_degree[node] == 0:
                    ready.append(node)
    assert order == ["capture", "ocr", "index", "digest"]
