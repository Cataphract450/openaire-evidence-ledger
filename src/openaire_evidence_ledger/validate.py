from __future__ import annotations

import math
from typing import Any

from .integrity import (
    canonical_json_sha256,
    evidence_claim_id,
    is_timezone_aware_timestamp,
    validate_graph_entity_url,
)


class ValidationError(ValueError):
    pass


def validate_pack(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if payload.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")
    if payload.get("status") not in {"draft", "released"}:
        errors.append("status must be draft or released")
    if not is_timezone_aware_timestamp(payload.get("generated_at")):
        errors.append("generated_at must be an ISO 8601 timestamp with timezone")
    api = payload.get("api")
    source_retrieved_at = api.get("source_retrieved_at") if isinstance(api, dict) else None
    if not is_timezone_aware_timestamp(source_retrieved_at):
        errors.append("api.source_retrieved_at must be an ISO 8601 timestamp with timezone")
    records = payload.get("records")
    if not isinstance(records, list) or not records:
        errors.append("records must be a non-empty list")
        return errors
    seen_claim_ids: set[str] = set()
    record_ids: set[str] = set()
    decisions: list[str] = []
    for index, record in enumerate(records):
        prefix = f"records[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{prefix} must be an object")
            continue
        record_id = record.get("record_id")
        if not record_id:
            errors.append(f"{prefix}.record_id is required")
        else:
            record_id = str(record_id)
            if record_id in record_ids:
                errors.append(f"{prefix}.record_id is duplicated")
            record_ids.add(record_id)
        decision = str(record.get("decision", ""))
        decisions.append(decision)
        if decision not in {"pending", "accepted", "rejected"}:
            errors.append(f"{prefix}.decision is invalid")
        if decision != "pending" and not str(record.get("review_note", "")).strip():
            errors.append(f"{prefix}.review_note is required for a non-pending decision")
        missing_required = record.get("missing_required")
        if not isinstance(missing_required, list):
            errors.append(f"{prefix}.missing_required must be a list")
        elif bool(record.get("ready_for_follow_up")) != (len(missing_required) == 0):
            errors.append(f"{prefix}.ready_for_follow_up disagrees with missing_required")
        claims = record.get("evidence", [])
        if not isinstance(claims, list):
            errors.append(f"{prefix}.evidence must be a list")
            continue
        for claim_index, claim in enumerate(claims):
            claim_prefix = f"{prefix}.evidence[{claim_index}]"
            if not isinstance(claim, dict):
                errors.append(f"{claim_prefix} must be an object")
                continue
            if claim.get("kind") != "graph_fact":
                errors.append(f"{claim_prefix}.kind must be graph_fact")
            if not str(claim.get("normalization", "")):
                errors.append(f"{claim_prefix}.normalization is required")
            if claim.get("record_id") != record_id:
                errors.append(f"{claim_prefix}.record_id does not match its record")
            if not str(claim.get("json_pointer", "")).startswith("/"):
                errors.append(f"{claim_prefix}.json_pointer must start with /")
            source_url = str(claim.get("source_url", ""))
            try:
                validate_graph_entity_url(str(record_id), source_url)
            except ValueError:
                errors.append(f"{claim_prefix}.source_url must match its OpenAIRE record id")
            if not is_timezone_aware_timestamp(claim.get("retrieved_at")):
                errors.append(f"{claim_prefix}.retrieved_at must include a timezone")
            elif claim.get("retrieved_at") != source_retrieved_at:
                errors.append(f"{claim_prefix}.retrieved_at disagrees with the source snapshot")
            if "value" not in claim:
                errors.append(f"{claim_prefix}.value is required")
            expected_value_sha256 = canonical_json_sha256(claim.get("value"))
            value_sha256 = str(claim.get("value_sha256", ""))
            if value_sha256 != expected_value_sha256:
                errors.append(f"{claim_prefix}.value_sha256 does not match value")
            claim_id = str(claim.get("claim_id", ""))
            if not claim_id:
                errors.append(f"{claim_prefix}.claim_id is required")
            elif claim_id != evidence_claim_id(
                str(record_id),
                str(claim.get("json_pointer", "")),
                value_sha256,
            ):
                errors.append(f"{claim_prefix}.claim_id does not match its evidence fields")
            elif claim_id in seen_claim_ids:
                errors.append(f"{claim_prefix}.claim_id is duplicated")
            seen_claim_ids.add(claim_id)

    mcp = payload.get("mcp")
    if not isinstance(mcp, dict):
        errors.append("mcp must be an object")
    else:
        mcp_status = mcp.get("status")
        verified_ids = mcp.get("verified_candidate_ids")
        rejected_count = mcp.get("rejected_candidate_count")
        calls = mcp.get("calls")
        tools = mcp.get("tools")
        if mcp_status not in {"not_run", "verified", "completed_without_verified_ids"}:
            errors.append("mcp.status is invalid")
        if not isinstance(verified_ids, list):
            errors.append("mcp.verified_candidate_ids must be a list")
            verified_ids = []
        seen_verified_ids: set[str] = set()
        for record_id in verified_ids:
            if not isinstance(record_id, str):
                errors.append("mcp.verified_candidate_ids must contain only strings")
                continue
            if record_id in seen_verified_ids:
                errors.append("mcp.verified_candidate_ids must be unique")
            seen_verified_ids.add(record_id)
            if record_id not in record_ids:
                errors.append("mcp.verified_candidate_ids contains an id absent from records")
        if (
            isinstance(rejected_count, bool)
            or not isinstance(rejected_count, int)
            or rejected_count < 0
        ):
            errors.append("mcp.rejected_candidate_count must be a non-negative integer")
        if not isinstance(tools, list) or any(not isinstance(tool, str) for tool in tools):
            errors.append("mcp.tools must be a list of strings")
            tools = []
        elif len(tools) != len(set(tools)):
            errors.append("mcp.tools must be unique")
        if not isinstance(calls, list):
            errors.append("mcp.calls must be a list")
            calls = []
        for call_index, call in enumerate(calls):
            call_prefix = f"mcp.calls[{call_index}]"
            if not isinstance(call, dict):
                errors.append(f"{call_prefix} must be an object")
                continue
            tool = call.get("tool")
            if tool not in tools:
                errors.append(f"{call_prefix}.tool is absent from mcp.tools")
            call_verified = call.get("verified_record_ids")
            if not isinstance(call_verified, list):
                errors.append(f"{call_prefix}.verified_record_ids must be a list")
            else:
                for record_id in call_verified:
                    if not isinstance(record_id, str):
                        errors.append(
                            f"{call_prefix}.verified_record_ids must contain only strings"
                        )
                        continue
                    if record_id not in record_ids:
                        errors.append(
                            f"{call_prefix}.verified_record_ids contains an id absent from records"
                        )
            call_rejected_count = call.get("rejected_candidate_count")
            if (
                isinstance(call_rejected_count, bool)
                or not isinstance(call_rejected_count, int)
                or call_rejected_count < 0
            ):
                errors.append(
                    f"{call_prefix}.rejected_candidate_count must be a non-negative integer"
                )
            latency = call.get("latency_ms")
            if latency is not None and (
                isinstance(latency, bool)
                or not isinstance(latency, int | float)
                or latency < 0
                or not math.isfinite(float(latency))
            ):
                errors.append(f"{call_prefix}.latency_ms must be finite and non-negative")
        if mcp_status == "not_run":
            if (
                mcp.get("server") is not None
                or tools
                or calls
                or verified_ids
                or rejected_count != 0
            ):
                errors.append("mcp.not_run must not claim tools, calls, candidates, or a server")
        elif mcp_status == "verified" and not verified_ids:
            errors.append("mcp.verified requires at least one verified candidate id")
        elif mcp_status == "completed_without_verified_ids" and verified_ids:
            errors.append(
                "mcp.completed_without_verified_ids cannot contain verified candidate ids"
            )
    expected_status = (
        "released" if "accepted" in decisions and "pending" not in decisions else "draft"
    )
    if payload.get("status") != expected_status:
        errors.append(f"status must be {expected_status} for the recorded human decisions")
    return errors
