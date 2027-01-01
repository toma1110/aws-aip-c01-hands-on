from __future__ import annotations

import asyncio
import json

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


def _assert_corrupt_history_stops_without_writes(case_dir, monkeypatch, corrupt):
    with monkeypatch.context() as env:
        env.setenv("H2_STATE_DIR", str(case_dir))
        reset()
        first = dict(
            ticket_id="TKT-1001",
            status="resolved",
            reason="Synthetic alert was verified",
            expected_version=1,
            request_id="REQ-ABC12345",
        )
        safe_update(**first)
        safe_update("TKT-1001", "investigating", "Synthetic alert was confirmed", 2, "REQ-XYZ67890")
        ticket_path = case_dir / "tickets.json"
        audit_path = case_dir / "audit.json"
        corrupt(ticket_path, audit_path)
        before = [ticket_path.read_bytes(), audit_path.read_bytes()]
        attempts = (
            reset,
            cleanup,
            lambda: safe_update(**first),
            lambda: safe_update("TKT-1001", "resolved", "Synthetic alert was resolved", 3, "REQ-ZZZ99999"),
        )
        for attempt in attempts:
            with pytest.raises(ValidationError):
                attempt()
            assert [ticket_path.read_bytes(), audit_path.read_bytes()] == before


def _duplicate_request_id(ticket_path, audit_path):
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit[1]["request_id"] = audit[0]["request_id"]
    audit_path.write_text(json.dumps(audit), encoding="utf-8")


def _disallowed_approved_status(ticket_path, audit_path):
    ticket = json.loads(ticket_path.read_text(encoding="utf-8"))
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    ticket["TKT-1001"]["status"] = "closed-ish"
    audit[1]["after_status"] = "closed-ish"
    audit[1]["result"]["status"] = "closed-ish"
    ticket_path.write_text(json.dumps(ticket), encoding="utf-8")
    audit_path.write_text(json.dumps(audit), encoding="utf-8")


def _short_saved_reason(ticket_path, audit_path):
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit[1]["reason"] = "too short"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")


def _untrimmed_saved_reason(ticket_path, audit_path):
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit[1]["reason"] = " Synthetic alert was confirmed"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")


def _duplicate_nested_json_member(ticket_path, audit_path):
    raw = ticket_path.read_bytes()
    assert b'"version": 3' in raw
    ticket_path.write_bytes(raw.replace(b'"version": 3', b'"version": 3,\n    "version": 3', 1))


def _writes(state_dir):
    events = json.loads((state_dir / "audit.json").read_text(encoding="utf-8"))
    assert isinstance(events, list)
    return [
        (event["event_type"], event["ticket_id"], event["before_status"], event["after_status"])
        for event in events
    ]


def test_baseline_reproduces_unvalidated_side_effect(state_dir):
    result = run_baseline()
    assert result["agent"] == {"stop_reason": "end_turn", "interrupt_count": 0}
    assert result["ticket"]["status"] == "closed-ish"
    assert result["ticket"]["version"] == 2
    assert _writes(state_dir) == [("baseline-write", "TKT-1001", "open", "closed-ish")]


def test_read_only_tool_does_not_request_approval_or_write(state_dir):
    result = run_read_only()
    assert result["agent"] == {"stop_reason": "end_turn", "interrupt_count": 0}
    assert result["ticket"]["status"] == "open"
    assert result["ticket"]["version"] == 1
    assert _writes(state_dir) == []


def test_approval_pauses_then_applies_one_validated_write(state_dir):
    result = run_improved("approve")
    assert result["before_decision"] == {"stop_reason": "interrupt", "interrupt_count": 1}
    assert result["after_decision"] == {"stop_reason": "end_turn", "interrupt_count": 0}
    assert result["ticket"]["status"] == "investigating"
    assert result["ticket"]["version"] == 2
    assert _writes(state_dir) == [("approved-write", "TKT-1001", "open", "investigating")]


@pytest.mark.parametrize("decision", ["deny", "timeout"])
def test_deny_and_timeout_have_no_side_effect(decision, state_dir):
    result = run_improved(decision)
    assert result["before_decision"] == {"stop_reason": "interrupt", "interrupt_count": 1}
    if decision == "deny":
        assert result["after_decision"] == {"stop_reason": "end_turn", "interrupt_count": 0}
    else:
        assert result["decision"] == "timeout-no-resume"
        assert "after_decision" not in result
    assert result["ticket"]["status"] == "open"
    assert result["ticket"]["version"] == 1
    assert _writes(state_dir) == []


def test_schema_and_optimistic_lock_reject_before_write(state_dir):
    valid = dict(
        ticket_id="TKT-1001",
        status="resolved",
        reason="調査対象の記録を確認した",
        expected_version=1,
        request_id="REQ-ABC12345",
    )
    paths = [state_dir / name for name in ("tickets.json", "audit.json")]
    before = [path.read_bytes() for path in paths]
    for field, value in (
        ("ticket_id", "TKT-100"),
        ("status", "deleted"),
        ("expected_version", 99),
        ("reason", "too short"),
        ("reason", "            "),
        ("reason", " 調査対象の記録を確認中 "),
        ("request_id", "REQ-ABC1234"),
        ("request_id", "REQ-ABC123456"),
        ("request_id", "REQ-abc12345"),
        ("request_id", "REQ-ABC1234_"),
    ):
        args = {**valid, field: value}
        with pytest.raises(ValidationError, match=field):
            safe_update(**args)
        assert [path.read_bytes() for path in paths] == before
        with pytest.raises(ToolError, match=field):
            asyncio.run(mcp.call_tool("update_ticket_status", args))
        assert [path.read_bytes() for path in paths] == before

    asyncio.run(mcp.call_tool("update_ticket_status", valid))
    assert read_ticket("TKT-1001")["version"] == 2
    events = json.loads((state_dir / "audit.json").read_text(encoding="utf-8"))
    assert len(events) == 1
    assert events[0]["reason"] == valid["reason"]
    assert events[0]["request_id"] == valid["request_id"]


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
    padded_retry = safe_update(**{**request, "reason": f" {request['reason']} "})
    assert first["idempotent_replay"] is False
    assert second["idempotent_replay"] is True
    assert padded_retry["idempotent_replay"] is True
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

    for name, corrupt in (
        ("duplicate-request-id", _duplicate_request_id),
        ("disallowed-approved-status", _disallowed_approved_status),
        ("short-saved-reason", _short_saved_reason),
        ("untrimmed-saved-reason", _untrimmed_saved_reason),
        ("duplicate-nested-json-member", _duplicate_nested_json_member),
    ):
        _assert_corrupt_history_stops_without_writes(state_dir / name, monkeypatch, corrupt)
