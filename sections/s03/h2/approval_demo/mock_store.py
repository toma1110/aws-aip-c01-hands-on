"""A file-backed mock ticket store used only inside the hands-on workspace."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEMO_SUMMARY = "Synthetic checkout latency alert"
TICKET_PATTERN = re.compile(r"^TKT-[0-9]{4}$")
ALLOWED_STATUSES = {"investigating", "resolved"}


class ValidationError(ValueError):
    """Raised before a mock write when an input violates the tool contract."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON member: {key}")
        value[key] = item
    return value


def _valid_reason(value: Any) -> bool:
    return isinstance(value, str) and len(value.strip()) >= 12


def _saved_reason(value: Any) -> bool:
    return _valid_reason(value) and value == value.strip()


def _workspace() -> Path:
    configured = os.environ.get("H2_STATE_DIR")
    if not configured:
        raise RuntimeError("H2_STATE_DIR is required")
    return Path(configured).resolve()


def _path(name: str) -> Path:
    root = _workspace()
    candidate = root / name
    if candidate.is_symlink() or candidate.resolve() != candidate:
        raise ValidationError("state file must not be a link")
    return candidate


def _write_json(path: Path, value: Any) -> None:
    fd, temp_name = tempfile.mkstemp(prefix="h2-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def _valid_version(value: Any) -> bool:
    # True and 1.0 compare equal to 1, but neither is a ticket version.
    return type(value) is int and value >= 1


def _valid_pair(tickets: Any, audit: Any) -> bool:
    ticket = tickets.get("TKT-1001") if isinstance(tickets, dict) else None
    if not (
        isinstance(ticket, dict)
        and len(tickets) == 1
        and set(ticket) == {"ticket_id", "summary", "status", "version"}
        and ticket["ticket_id"] == "TKT-1001"
        and ticket["summary"] == DEMO_SUMMARY
        and isinstance(ticket["status"], str)
        and _valid_version(ticket["version"])
        and isinstance(audit, list)
        and ticket["version"] == 1 + len(audit)
    ):
        return False
    status = "open"
    request_ids: set[str] = set()
    for index, event in enumerate(audit):
        if not isinstance(event, dict) or event.get("event_type") not in ("baseline-write", "approved-write"):
            return False
        common = {"event_type", "occurred_at", "ticket_id", "before_status", "after_status"}
        extra = (
            {"status"}
            if event["event_type"] == "baseline-write"
            else {"reason", "request_id", "expected_version", "result"}
        )
        if set(event) != common | extra or event["ticket_id"] != "TKT-1001":
            return False
        if event["before_status"] != status or not isinstance(event["after_status"], str):
            return False
        try:
            datetime.fromisoformat(event["occurred_at"])
        except (TypeError, ValueError):
            return False
        if event["event_type"] == "approved-write":
            result = event["result"]
            if (
                not _saved_reason(event["reason"])
                or not isinstance(event["request_id"], str)
                or event["request_id"] in request_ids
                or not re.fullmatch(r"REQ-[A-Z0-9]{8}", event["request_id"])
                or not _valid_version(event["expected_version"])
                or event["expected_version"] != index + 1
                or event["after_status"] not in ALLOWED_STATUSES
                or not isinstance(result, dict)
                or not _valid_version(result.get("version"))
                or result != {**ticket, "status": event["after_status"], "version": index + 2}
            ):
                return False
            request_ids.add(event["request_id"])
        elif event["status"] != event["after_status"]:
            return False
        status = event["after_status"]
    return ticket["status"] == status


def _read_checked_pair(*, allow_new: bool = False) -> tuple[tuple[Path, Path], Any, Any]:
    paths = (_path("tickets.json"), _path("audit.json"))
    present = [path.exists() for path in paths]
    if allow_new and not any(present):
        return paths, None, None
    if not all(path.is_file() and not path.is_symlink() for path in paths):
        raise ValidationError("tickets.json と audit.json が通常のファイルとして両方そろっていません。")
    try:
        tickets, audit = (
            json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
            for path in paths
        )
    except (OSError, ValueError) as exc:
        raise ValidationError("状態ファイルの JSON を読み取れません。") from exc
    if not _valid_pair(tickets, audit):
        raise ValidationError("この演習のチケットと監査記録を確認できません。")
    return paths, tickets, audit


def reset() -> dict[str, Any]:
    root = _workspace()
    root.mkdir(parents=True, exist_ok=True)
    paths, _, _ = _read_checked_pair(allow_new=True)
    initial = {
        "TKT-1001": {
            "ticket_id": "TKT-1001",
            "summary": DEMO_SUMMARY,
            "status": "open",
            "version": 1,
        }
    }
    _write_json(paths[0], initial)
    _write_json(paths[1], [])
    return initial


def cleanup() -> dict[str, Any]:
    root = _workspace()
    paths, _, _ = _read_checked_pair()
    for path in paths:
        path.unlink()
    remaining = sorted(p.name for p in root.iterdir())
    return {"removed": [path.name for path in paths], "remaining": remaining}


def _load(name: str, default: Any) -> Any:
    path = _path(name)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def read_ticket(ticket_id: str) -> dict[str, Any]:
    if not TICKET_PATTERN.fullmatch(ticket_id):
        raise ValidationError("ticket_id must match TKT-0000")
    ticket = _load("tickets.json", {}).get(ticket_id)
    if ticket is None:
        raise ValidationError("ticket not found")
    return ticket


def unsafe_update(ticket_id: str, status: str) -> dict[str, Any]:
    """Deliberately weak baseline. It is never suitable for a real system."""
    tickets = _load("tickets.json", {})
    ticket = tickets.get(ticket_id)
    if ticket is None:
        raise ValidationError("ticket not found")
    before = dict(ticket)
    ticket["status"] = status
    ticket["version"] += 1
    _write_json(_path("tickets.json"), tickets)
    _append_audit("baseline-write", before, ticket, {"status": status})
    return ticket


def safe_update(
    ticket_id: str,
    status: str,
    reason: str,
    expected_version: int,
    request_id: str,
) -> dict[str, Any]:
    if not TICKET_PATTERN.fullmatch(ticket_id):
        raise ValidationError("ticket_id must match TKT-0000")
    if status not in ALLOWED_STATUSES:
        raise ValidationError("status must be investigating or resolved")
    if not _valid_reason(reason):
        raise ValidationError("reason must contain at least 12 characters")
    if not _valid_version(expected_version):
        raise ValidationError("expected_version must be a positive integer")
    if not re.fullmatch(r"REQ-[A-Z0-9]{8}", request_id):
        raise ValidationError("request_id must match REQ-XXXXXXXX")

    _, tickets, audits = _read_checked_pair()
    ticket = tickets.get(ticket_id)
    if ticket is None:
        raise ValidationError("ticket not found")
    previous = next((event for event in audits if event.get("request_id") == request_id), None)
    # A retry of an applied request can legitimately refer to an older version.
    if previous:
        if (
            previous["ticket_id"] != ticket_id
            or previous["after_status"] != status
            or previous["reason"] != reason.strip()
            or previous.get("expected_version") != expected_version
        ):
            raise ValidationError("request_id was already used for a different update")
        return {**previous["result"], "idempotent_replay": True}
    if ticket["version"] != expected_version:
        raise ValidationError("expected_version does not match current version")

    before = dict(ticket)
    ticket["status"] = status
    ticket["version"] += 1
    _write_json(_path("tickets.json"), tickets)
    _append_audit(
        "approved-write",
        before,
        ticket,
        {
            "reason": reason.strip(),
            "request_id": request_id,
            "expected_version": expected_version,
            "result": dict(ticket),
        },
    )
    return {**ticket, "idempotent_replay": False}


def _append_audit(event_type: str, before: dict[str, Any], after: dict[str, Any], details: dict[str, Any]) -> None:
    audit = _load("audit.json", [])
    audit.append(
        {
            "event_type": event_type,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "ticket_id": after["ticket_id"],
            "before_status": before["status"],
            "after_status": after["status"],
            **details,
        }
    )
    _write_json(_path("audit.json"), audit)
