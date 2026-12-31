from __future__ import annotations

import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from approval_demo.mcp_server import mcp
from approval_demo.mock_store import ValidationError, cleanup, read_ticket, reset, safe_update
from approval_demo.scenario import run_baseline, run_improved, run_read_only


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("H2_STATE_DIR", str(tmp_path))
    reset()
    return tmp_path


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


def _assert_bad_versions_rejected(request, state_dir):
    paths = [state_dir / name for name in ("tickets.json", "audit.json")]
    before = [path.read_bytes() for path in paths]
    for invalid in (True, False, "1", 1.0, 0, -1, None):
        args = {**request, "expected_version": invalid}
        with pytest.raises(ValidationError, match="expected_version"):
            safe_update(**args)
        with pytest.raises(ToolError, match="expected_version"):
            asyncio.run(mcp.call_tool("update_ticket_status", args))
        assert [path.read_bytes() for path in paths] == before


def test_request_id_makes_retry_idempotent(state_dir):
    request = dict(
        ticket_id="TKT-1001",
        status="resolved",
        reason="Synthetic alert was verified",
        expected_version=1,
        request_id="REQ-ABC12345",
    )
    _assert_bad_versions_rejected(request, state_dir)
    first = safe_update(**request)
    _assert_bad_versions_rejected(request, state_dir)
    second = safe_update(**request)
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


def test_cleanup_only_removes_the_two_demo_files(state_dir, monkeypatch):
    wrong = state_dir / "wrong"
    with monkeypatch.context() as env:
        env.setenv("H2_STATE_DIR", str(wrong))
        with pytest.raises(ValidationError):
            cleanup()
        assert not wrong.exists()

    tickets = state_dir / "tickets.json"
    audit = state_dir / "audit.json"
    original = tickets.read_bytes()
    audit.unlink()
    with pytest.raises(ValidationError):
        cleanup()
    assert tickets.read_bytes() == original
    with pytest.raises(ValidationError):
        reset()
    assert tickets.read_bytes() == original and not audit.exists()

    audit.write_text("[]", encoding="utf-8")
    tickets.write_text("{}", encoding="utf-8")
    with pytest.raises(ValidationError):
        cleanup()
    assert tickets.read_bytes() == b"{}" and audit.read_bytes() == b"[]"
    with pytest.raises(ValidationError):
        reset()
    assert tickets.read_bytes() == b"{}" and audit.read_bytes() == b"[]"

    tickets.write_bytes(original + b" ")
    for foreign_audit in (b"{}", b'[{"ticket_id":"TKT-1001","event_type":"approved-write","memo":"other"}]'):
        audit.write_bytes(foreign_audit)
        foreign_tickets = tickets.read_bytes()
        with pytest.raises(ValidationError):
            cleanup()
        assert tickets.read_bytes() == foreign_tickets and audit.read_bytes() == foreign_audit
        with pytest.raises(ValidationError):
            reset()
        assert tickets.read_bytes() == foreign_tickets and audit.read_bytes() == foreign_audit

    tickets.write_bytes(original)
    audit.write_bytes(b"[]")
    reset()
    memo = state_dir / "memo.txt"
    memo.write_text("keep", encoding="utf-8")
    assert cleanup() == {"removed": ["tickets.json", "audit.json"], "remaining": ["memo.txt"]}
    assert memo.read_bytes() == b"keep"
    memo.unlink()
    reset()
    assert cleanup() == {"removed": ["tickets.json", "audit.json"], "remaining": []}
    assert list(state_dir.iterdir()) == []
    with pytest.raises(ValidationError):
        cleanup()
