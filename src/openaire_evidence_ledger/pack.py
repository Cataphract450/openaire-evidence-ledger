from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .client import DEFAULT_BASE_URL, OpenAIREClient
from .integrity import (
    canonical_json_sha256,
    is_timezone_aware_timestamp,
    validate_graph_entity_url,
)
from .mcp import no_mcp_run, verify_mcp_trace
from .models import EvidencePack, QuestionSpec
from .normalize import normalize_record
from .review import apply_decisions, load_decisions


def snapshot_live(spec: QuestionSpec, client: OpenAIREClient | None = None) -> dict[str, Any]:
    client = client or OpenAIREClient()
    retrieved_at = datetime.now(UTC).isoformat()
    combined_search = client.search_products(spec)
    combined_records = combined_search.data.get("results", [])
    if not isinstance(combined_records, list):
        raise ValueError("Graph API search response does not contain a results list")

    searches = [
        {
            "scope": "combined",
            "request_url": combined_search.request_url,
            "elapsed_ms": combined_search.elapsed_ms,
            "header": combined_search.data.get("header", {}),
        }
    ]
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    for product_type in spec.types:
        response = client.search_products(replace(spec, types=(product_type,)))
        type_records = response.data.get("results", [])
        if not isinstance(type_records, list):
            raise ValueError(f"Graph API {product_type} search has no results list")
        searches.append(
            {
                "scope": f"type:{product_type}",
                "request_url": response.request_url,
                "elapsed_ms": response.elapsed_ms,
                "header": response.data.get("header", {}),
            }
        )
        first = next(
            (
                item
                for item in type_records
                if isinstance(item, dict) and item.get("id") and str(item["id"]) not in selected_ids
            ),
            None,
        )
        if first is not None:
            selected.append(first)
            selected_ids.add(str(first["id"]))
    for item in combined_records:
        if len(selected) >= spec.max_records:
            break
        if not isinstance(item, dict) or not item.get("id"):
            raise ValueError("Graph API returned a result without an id")
        record_id = str(item["id"])
        if record_id not in selected_ids:
            selected.append(item)
            selected_ids.add(record_id)

    records: list[dict[str, Any]] = []
    hydration: list[dict[str, Any]] = []
    for item in selected[: spec.max_records]:
        if not isinstance(item, dict) or not item.get("id"):
            raise ValueError("Graph API returned a result without an id")
        response = client.fetch_product(str(item["id"]))
        records.append(response.data)
        hydration.append(
            {
                "record_id": item["id"],
                "request_url": response.request_url,
                "elapsed_ms": response.elapsed_ms,
                "sha256": canonical_json_sha256(response.data),
            }
        )

    return {
        "schema_version": "1.0",
        "retrieved_at": retrieved_at,
        "api_version": "v3",
        "base_url": client.base_url,
        "search": {
            "request_url": combined_search.request_url,
            "elapsed_ms": combined_search.elapsed_ms,
            "header": combined_search.data.get("header", {}),
        },
        "searches": searches,
        "hydration": hydration,
        "records": records,
        "attribution": {
            "source": "OpenAIRE Graph",
            "license": "CC BY 4.0",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "dataset_doi": "https://doi.org/10.5281/zenodo.3516917",
            "changes": [
                "query-filtered and type-stratified selection",
                "selected metadata fields normalized into an evidence ledger",
                "HTML markup removed from descriptions for display",
                "provenance pointers and value hashes added",
            ],
        },
    }


def build_pack(
    spec: QuestionSpec,
    fixture: dict[str, Any],
    *,
    decisions_path: str | Path | None = None,
    mcp_trace_path: str | Path | None = None,
) -> EvidencePack:
    retrieved_at = fixture.get("retrieved_at")
    if not is_timezone_aware_timestamp(retrieved_at):
        raise ValueError("Fixture retrieved_at must be an ISO 8601 timestamp with timezone")
    retrieved_at = str(retrieved_at)
    hydration = {
        str(item.get("record_id")): item
        for item in fixture.get("hydration", [])
        if isinstance(item, dict) and item.get("record_id")
    }
    base_url = str(fixture.get("base_url") or DEFAULT_BASE_URL).rstrip("/")
    if base_url != DEFAULT_BASE_URL:
        raise ValueError(f"Fixture base_url must be the official OpenAIRE Graph v3 API: {base_url}")
    records = []
    seen_record_ids: set[str] = set()
    for raw in fixture.get("records", []):
        if not isinstance(raw, dict):
            raise ValueError("Fixture records must be JSON objects")
        record_id = str(raw.get("id") or "")
        if not record_id:
            raise ValueError("Fixture record is missing its required OpenAIRE id")
        if record_id in seen_record_ids:
            raise ValueError(f"Fixture contains duplicate OpenAIRE id: {record_id}")
        seen_record_ids.add(record_id)
        hydration_item = hydration.get(record_id)
        if not hydration_item:
            raise ValueError(f"Fixture has no hydration manifest for {record_id}")
        expected_sha256 = str(hydration_item.get("sha256") or "")
        actual_sha256 = canonical_json_sha256(raw)
        if not expected_sha256 or expected_sha256 != actual_sha256:
            raise ValueError(f"Fixture hydration hash mismatch for {record_id}")
        source_url = str(
            hydration_item.get("request_url")
            or f"{base_url}/research-products/{quote(record_id, safe='')}"
        )
        validate_graph_entity_url(record_id, source_url)
        records.append(
            normalize_record(
                raw,
                source_url=source_url,
                retrieved_at=retrieved_at,
                spec=spec,
            )
        )

    if not records:
        raise ValueError("Cannot build an evidence pack without records")
    apply_decisions(records, load_decisions(decisions_path))
    mcp = verify_mcp_trace(mcp_trace_path, records) if mcp_trace_path else no_mcp_run()

    accepted = [record for record in records if record.decision == "accepted"]
    pending = [record for record in records if record.decision == "pending"]
    status = "released" if accepted and not pending else "draft"
    warnings = [
        "This pack verifies OpenAIRE metadata fields, not the scientific claims in the outputs.",
        "The search is a reproducible shortlist, not a systematic or exhaustive review.",
        "Citation counts and metadata completeness are not scientific quality scores.",
    ]
    if mcp["status"] == "not_run":
        warnings.append("No Alien MCP run is claimed in this build.")
    if pending:
        warnings.append(f"{len(pending)} record(s) still require a human decision.")

    return EvidencePack(
        schema_version="1.0",
        generated_at=datetime.now(UTC).isoformat(),
        status=status,
        question=spec,
        api={
            "version": fixture.get("api_version", "v3"),
            "base_url": base_url,
            "source_retrieved_at": retrieved_at,
            "search": fixture.get("search", {}),
            "searches": fixture.get("searches", [fixture.get("search", {})]),
            "hydrated_record_count": len(records),
            "snapshot_sha256": canonical_json_sha256(fixture),
            "attribution": fixture.get("attribution", {}),
        },
        mcp=mcp,
        records=records,
        warnings=warnings,
    )
