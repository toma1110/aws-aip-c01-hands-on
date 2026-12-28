from __future__ import annotations

import os

import pytest

from approval_demo.mock_store import ValidationError, cleanup, read_ticket, reset, safe_update
from approval_demo.scenario import run_baseline, run_improved, run_read_only


@pytest.fixture(autouse=True)
def state_dir(tmp_path):
    os.environ["H2_STATE_DIR"] = str(tmp_path)
    reset()
    yield tmp_path
    cleanup()


def test_baseline_reproduces_unvalidated_side_effect():
    result = run_baseline()
    assert result["ticket"]["status"] == "closed-ish"


def test_read_only_tool_does_not_request_approval_or_write():
    result = run_read_only()
    assert result["agent"] == {"stop_reason": "end_turn", "interrupt_count": 0}
    assert result["ticket"]["status"] == "open"
    assert result["ticket"]["version"] == 1


def test_approval_pauses_then_applies_one_validated_write():
    result = run_improved("approve")
    assert result["before_decision"] == {"stop_reason": "interrupt", "interrupt_count": 1}
    assert result["ticket"]["status"] == "investigating"
    assert result["ticket"]["version"] == 2


@pytest.mark.parametrize("decision", ["deny", "timeout"])
def test_deny_and_timeout_have_no_side_effect(decision):
    result = run_improved(decision)
    assert result["ticket"]["status"] == "open"
    assert result["ticket"]["version"] == 1


def test_schema_and_optimistic_lock_reject_before_write():
    before = read_ticket("TKT-1001")
    with pytest.raises(ValidationError):
        safe_update("TKT-1001", "deleted", "Synthetic reason is long enough", 1, "REQ-ABC12345")
    with pytest.raises(ValidationError):
        safe_update("TKT-1001", "resolved", "Synthetic reason is long enough", 99, "REQ-ABC12345")
    assert read_ticket("TKT-1001") == before


def test_request_id_makes_retry_idempotent():
    first = safe_update("TKT-1001", "resolved", "Synthetic alert was verified", 1, "REQ-ABC12345")
    second = safe_update("TKT-1001", "resolved", "Synthetic alert was verified", 1, "REQ-ABC12345")
    assert first["idempotent_replay"] is False
    assert second["idempotent_replay"] is True
    assert second["version"] == 2


def test_retry_returns_original_result_after_later_update(state_dir):
    request = ("TKT-1001", "investigating", "Synthetic alert was confirmed", 1, "REQ-ABC12345")
    first = safe_update(*request)
    safe_update("TKT-1001", "resolved", "Synthetic alert was resolved", 2, "REQ-XYZ67890")
    audit = (state_dir / "audit.json").read_bytes()

    replay = safe_update(*request)
    assert replay == {**first, "idempotent_replay": True}
    assert (replay["status"], replay["version"]) == ("investigating", 2)
    with pytest.raises(ValidationError, match="expected_version"):
        safe_update(*request[:-1], "REQ-NEW12345")

    current = read_ticket("TKT-1001")
    assert (current["status"], current["version"]) == ("resolved", 3)
    assert (state_dir / "audit.json").read_bytes() == audit


@pytest.mark.parametrize(
    "change",
    [
        {"status": "resolved"},
        {"reason": "A different synthetic reason"},
        {"expected_version": 3},
    ],
)
def test_request_id_cannot_be_reused_for_different_input(state_dir, change):
    request = dict(
        ticket_id="TKT-1001",
        status="investigating",
        reason="Synthetic alert was confirmed",
        expected_version=1,
        request_id="REQ-ABC12345",
    )
    safe_update(**request)
    safe_update("TKT-1001", "resolved", "Synthetic alert was resolved", 2, "REQ-XYZ67890")
    before = read_ticket("TKT-1001")
    audit = (state_dir / "audit.json").read_bytes()

    with pytest.raises(ValidationError, match="request_id"):
        safe_update(**{**request, **change})

    assert read_ticket("TKT-1001") == before
    assert (state_dir / "audit.json").read_bytes() == audit


def test_cleanup_leaves_no_generated_state(state_dir):
    result = cleanup()
    assert result["remaining"] == []
    assert list(state_dir.iterdir()) == []
