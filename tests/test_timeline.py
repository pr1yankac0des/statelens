"""Tests for statelens.timeline — call tree reconstruction."""

from __future__ import annotations

from pathlib import Path

from statelens.session import record_script
from statelens.timeline import build_call_tree


def _find_node(nodes: list, function_name: str):
    """Recursively search a call tree for the first node with a given function name."""
    for node in nodes:
        if node.function_name == function_name:
            return node
        found = _find_node(node.children, function_name)
        if found is not None:
            return found
    return None


def test_build_call_tree_produces_roots(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    timeline = build_call_tree(result.events)
    assert len(timeline.roots) >= 1
    # The module-level frame (<module>) is the true root; "main" is a
    # descendant of it, invoked from the `if __name__ == "__main__":` guard.
    assert timeline.roots[0].function_name == "<module>"
    assert _find_node(timeline.roots, "main") is not None


def test_call_tree_nests_children_correctly(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    timeline = build_call_tree(result.events)
    main_node = _find_node(timeline.roots, "main")
    assert main_node is not None
    child_names = {c.function_name for c in main_node.children}
    assert "compute" in child_names

    compute_node = next(c for c in main_node.children if c.function_name == "compute")
    grandchild_names = {c.function_name for c in compute_node.children}
    assert "add" in grandchild_names


def test_call_tree_records_return_values(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    timeline = build_call_tree(result.events)
    main_node = _find_node(timeline.roots, "main")
    assert main_node is not None
    compute_node = next(c for c in main_node.children if c.function_name == "compute")
    add_nodes = [c for c in compute_node.children if c.function_name == "add"]
    assert len(add_nodes) == 3
    for node in add_nodes:
        assert node.returned
        assert not node.raised


def test_call_tree_marks_exceptions(crashing_script: Path) -> None:
    result = record_script(str(crashing_script))
    timeline = build_call_tree(result.events)
    all_nodes = []

    def collect(nodes: list) -> None:
        for n in nodes:
            all_nodes.append(n)
            collect(n.children)

    collect(timeline.roots)
    assert any(n.raised for n in all_nodes)


def test_find_call_by_id(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    timeline = build_call_tree(result.events)
    some_call_id = next(iter(timeline.nodes_by_call_id.keys()))
    node = timeline.find_call(some_call_id)
    assert node is not None
    assert node.call_id == some_call_id


def test_find_call_missing_returns_none(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    timeline = build_call_tree(result.events)
    assert timeline.find_call(999999) is None


def test_call_node_to_dict_is_serializable(sample_script: Path) -> None:
    import json

    result = record_script(str(sample_script))
    timeline = build_call_tree(result.events)
    payload = [node.to_dict() for node in timeline.roots]
    json.dumps(payload)  # should not raise


def test_timeline_exceptions_helper(crashing_script: Path) -> None:
    result = record_script(str(crashing_script))
    timeline = build_call_tree(result.events)
    exceptions = timeline.exceptions()
    assert len(exceptions) > 0
    assert all(e.event_type.value == "exception" for e in exceptions)


def test_timeline_total_duration_nonnegative(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    timeline = build_call_tree(result.events)
    assert timeline.total_duration() >= 0
