from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Decision, NormalizedRecord

VALID_DECISIONS: set[str] = {"pending", "accepted", "rejected"}


def load_decisions(path: str | Path | None) -> dict[str, dict[str, str]]:
    if path is None:
        return {}
    source = Path(path)
    if not source.exists():
        return {}
    payload = json.loads(source.read_text(encoding="utf-8"))
    decisions = payload.get("decisions", {})
    if not isinstance(decisions, dict):
        raise ValueError("decisions.json must contain a decisions object")
    result: dict[str, dict[str, str]] = {}
    for record_id, item in decisions.items():
        if not isinstance(item, dict):
            raise ValueError(f"Decision for {record_id} must be an object")
        decision = str(item.get("decision", "pending"))
        if decision not in VALID_DECISIONS:
            raise ValueError(f"Unsupported decision for {record_id}: {decision}")
        note = str(item.get("note", "")).strip()
        if decision != "pending" and not note:
            raise ValueError(f"A human review note is required for {record_id}")
        result[str(record_id)] = {
            "decision": decision,
            "note": note,
        }
    return result


def apply_decisions(
    records: list[NormalizedRecord],
    decisions: dict[str, dict[str, str]],
) -> None:
    known = {record.record_id for record in records}
    unknown = sorted(set(decisions) - known)
    if unknown:
        raise ValueError(f"Decisions reference unknown OpenAIRE ids: {', '.join(unknown)}")
    for record in records:
        item = decisions.get(record.record_id)
        if not item:
            continue
        decision = str(item.get("decision", "pending"))
        note = str(item.get("note", "")).strip()
        if decision not in VALID_DECISIONS:
            raise ValueError(f"Unsupported decision for {record.record_id}: {decision}")
        if decision != "pending" and not note:
            raise ValueError(f"A human review note is required for {record.record_id}")
        record.decision = decision  # type: ignore[assignment]
        record.review_note = note


def update_decision_file(
    path: str | Path,
    *,
    record_id: str,
    decision: Decision,
    note: str,
) -> None:
    if decision != "pending" and not note.strip():
        raise ValueError("A non-pending human decision requires a review note")
    target = Path(path)
    payload: dict[str, Any]
    if target.exists():
        payload = json.loads(target.read_text(encoding="utf-8"))
    else:
        payload = {"schema_version": "1.0", "decisions": {}}
    payload.setdefault("decisions", {})[record_id] = {
        "decision": decision,
        "note": note.strip(),
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
