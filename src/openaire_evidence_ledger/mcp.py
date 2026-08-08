from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .models import NormalizedRecord

SAFE_NUMERIC_ARGUMENTS = {"limit", "max_results", "page", "page_size"}
SAFE_BOOLEAN_ARGUMENTS = {"include_stats", "open_access_only"}
SAFE_ENUM_ARGUMENTS = {
    "type": {"publication", "dataset", "software", "other"},
    "sort_direction": {"ASC", "DESC", "asc", "desc"},
}
SAFE_TOOL_NAME = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


def _safe_latency(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value < 0 or not math.isfinite(float(value)):
        return None
    return value


def _summarize_arguments(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        count = 1 if value is not None else 0
        return {
            "safe_values": {},
            "redacted_argument_count": count,
            "total_argument_count": count,
        }
    safe_values: dict[str, Any] = {}
    for key, item in value.items():
        key = str(key)
        safe_numeric = (
            key in SAFE_NUMERIC_ARGUMENTS
            and isinstance(item, int | float)
            and not isinstance(item, bool)
            and item >= 0
            and math.isfinite(float(item))
        )
        safe_boolean = key in SAFE_BOOLEAN_ARGUMENTS and isinstance(item, bool)
        safe_enum = (
            key in SAFE_ENUM_ARGUMENTS
            and isinstance(item, str)
            and item in SAFE_ENUM_ARGUMENTS[key]
        )
        if safe_numeric or safe_boolean or safe_enum:
            safe_values[key] = item
    return {
        "safe_values": safe_values,
        "redacted_argument_count": len(value) - len(safe_values),
        "total_argument_count": len(value),
    }


def no_mcp_run() -> dict[str, Any]:
    return {
        "status": "not_run",
        "server": None,
        "tools": [],
        "calls": [],
        "verified_candidate_ids": [],
        "rejected_candidate_count": 0,
        "note": (
            "Alien AI Gateway access has not been received yet. No MCP tool names or results "
            "are invented; a real tools/list trace will replace this marker."
        ),
    }


def verify_mcp_trace(
    path: str | Path,
    records: list[NormalizedRecord],
) -> dict[str, Any]:
    source = Path(path)
    payload = json.loads(source.read_text(encoding="utf-8"))
    tools = payload.get("tools", [])
    calls = payload.get("calls", [])
    if not isinstance(tools, list) or not tools:
        raise ValueError("MCP trace must contain the real non-empty tools/list result")
    if not isinstance(calls, list) or not calls:
        raise ValueError("MCP trace must contain at least one real tool call")
    known_tool_names = {
        str(item.get("name")) for item in tools if isinstance(item, dict) and item.get("name")
    }
    if not known_tool_names:
        raise ValueError("MCP tools/list does not contain any tool names")
    invalid_tool_names = sorted(
        name for name in known_tool_names if not SAFE_TOOL_NAME.fullmatch(name)
    )
    if invalid_tool_names:
        raise ValueError("MCP tools/list contains an unsafe tool name")

    graph_ids = {record.record_id for record in records}
    verified_candidates: list[str] = []
    rejected_candidates: set[str] = set()
    safe_calls: list[dict[str, Any]] = []
    for call in calls:
        if not isinstance(call, dict):
            raise ValueError("Each MCP call must be an object")
        tool_name = str(call.get("tool", ""))
        if tool_name not in known_tool_names:
            raise ValueError(f"MCP call uses a tool absent from tools/list: {tool_name}")
        raw_returned = call.get("returned_record_ids", [])
        if not isinstance(raw_returned, list):
            raise ValueError("MCP returned_record_ids must be a list")
        returned = [str(value) for value in raw_returned]
        verified_in_call = [record_id for record_id in returned if record_id in graph_ids]
        rejected_in_call = {record_id for record_id in returned if record_id not in graph_ids}
        verified_candidates.extend(verified_in_call)
        rejected_candidates.update(rejected_in_call)
        safe_calls.append(
            {
                "tool": tool_name,
                "arguments": _summarize_arguments(call.get("arguments", {})),
                "verified_record_ids": list(dict.fromkeys(verified_in_call)),
                "rejected_candidate_count": len(rejected_in_call),
                "latency_ms": _safe_latency(call.get("latency_ms")),
                "error_present": bool(call.get("error")),
            }
        )

    verified = list(dict.fromkeys(verified_candidates))
    return {
        "status": "verified" if verified else "completed_without_verified_ids",
        "server": "Alien AI Gateway",
        "tools": sorted(known_tool_names),
        "calls": safe_calls,
        "verified_candidate_ids": verified,
        "rejected_candidate_count": len(rejected_candidates),
        "note": (
            "MCP candidate ids are treated as candidates only. graph_fact claims are emitted "
            "solely for ids and values re-fetched from the OpenAIRE Graph API."
        ),
    }
