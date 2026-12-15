"""Tests for per-agent functional internal state tracking."""

import json

import pytest

from mochi.internal_state import InternalStateStore, STATE_DIMENSIONS


def test_new_agent_state_starts_unknown(tmp_path):
    store = InternalStateStore(tmp_path / "state.json")

    state = store.read("mochi-a")

    assert state["agent_id"] == "mochi-a"
    assert state["values"] == {name: None for name in STATE_DIMENSIONS}
    assert state["updated_at"] is None


def test_partial_updates_preserve_other_dimensions_and_persist(tmp_path):
    path = tmp_path / "state.json"
    store = InternalStateStore(path)

    first = store.update(
        "mochi-a",
        {"curiosity": 0.8, "uncertainty": 0.6},
        source="runtime_estimate",
        rationale="The task has unanswered questions.",
    )
    assert first["values"]["curiosity"] == 0.8
    assert first["values"]["uncertainty"] == 0.6
    assert first["values"]["confidence"] is None

    second = store.update(
        "mochi-a",
        {"confidence": 0.4},
        source="review",
        rationale="Evidence is incomplete.",
    )
    assert second["values"]["curiosity"] == 0.8
    assert second["values"]["uncertainty"] == 0.6
    assert second["values"]["confidence"] == 0.4

    restarted = InternalStateStore(path)
    assert restarted.read("mochi-a")["values"] == second["values"]


def test_agent_states_are_isolated(tmp_path):
    store = InternalStateStore(tmp_path / "state.json")
    store.update("mochi-a", {"focus": 0.9}, source="test")

    assert store.read("mochi-b")["values"]["focus"] is None
    assert store.read("mochi-a")["values"]["focus"] == 0.9


@pytest.mark.parametrize(
    "measurements",
    [
        {"unknown_dimension": 0.5},
        {"curiosity": -0.1},
        {"curiosity": 1.1},
        {"curiosity": float("nan")},
        {"curiosity": float("inf")},
        {"curiosity": True},
        {"curiosity": "high"},
        {},
    ],
)
def test_invalid_measurements_are_rejected(tmp_path, measurements):
    store = InternalStateStore(tmp_path / "state.json")

    with pytest.raises((TypeError, ValueError)):
        store.update("mochi-a", measurements, source="test")


def test_source_is_required(tmp_path):
    store = InternalStateStore(tmp_path / "state.json")

    with pytest.raises(ValueError):
        store.update("mochi-a", {"curiosity": 0.5}, source=" ")


def test_invalid_store_shape_is_rejected(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps([]), encoding="utf-8")
    store = InternalStateStore(path)

    with pytest.raises(ValueError):
        store.read("mochi-a")
