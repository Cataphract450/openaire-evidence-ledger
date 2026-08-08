from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any

from .integrity import canonical_json_sha256, evidence_claim_id
from .models import EvidenceClaim, NormalizedRecord, QuestionSpec


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain_text(value: str | None) -> str | None:
    if not value:
        return None
    parser = _TextExtractor()
    parser.feed(value)
    text = " ".join(unescape("".join(parser.parts)).split())
    return text or None


def _claim(
    *,
    record_id: str,
    field: str,
    json_pointer: str,
    value: Any,
    source_url: str,
    retrieved_at: str,
    normalization: str = "identity",
) -> EvidenceClaim:
    value_sha256 = canonical_json_sha256(value)
    claim_id = evidence_claim_id(record_id, json_pointer, value_sha256)
    return EvidenceClaim(
        claim_id=claim_id,
        record_id=record_id,
        field=field,
        json_pointer=json_pointer,
        value=value,
        value_sha256=value_sha256,
        source_url=source_url,
        retrieved_at=retrieved_at,
        normalization=normalization,
    )


def _strings(values: Iterable[Any]) -> list[str]:
    result: list[str] = []
    for value in values:
        if isinstance(value, str) and value.strip() and value not in result:
            result.append(value.strip())
    return result


def normalize_record(
    raw: dict[str, Any],
    *,
    source_url: str,
    retrieved_at: str | None = None,
    spec: QuestionSpec | None = None,
) -> NormalizedRecord:
    retrieved_at = retrieved_at or datetime.now(UTC).isoformat()
    record_id = str(raw.get("id") or "")
    if not record_id:
        raise ValueError("OpenAIRE record is missing its required id")

    raw_pids = [item for item in (raw.get("pids") or []) if isinstance(item, dict)]
    pids = [
        {"scheme": str(item.get("scheme", "")), "value": str(item.get("value", ""))}
        for item in raw_pids
        if item.get("value")
    ]
    instances = [item for item in (raw.get("instances") or []) if isinstance(item, dict)]
    public_urls = _strings(
        url
        for instance in instances
        for url in (instance.get("urls") or [])
        if isinstance(url, str) and url.startswith(("https://", "http://"))
    )
    licenses = _strings(instance.get("license") for instance in instances)
    collected = [item for item in (raw.get("collectedFrom") or []) if isinstance(item, dict)]
    provenance_sources = _strings(item.get("value") for item in collected)
    instance_provenance = []
    for instance in instances:
        instance_source = instance.get("collectedFrom")
        if isinstance(instance_source, dict):
            instance_provenance.append(instance_source.get("value"))
    provenance_sources = _strings([*provenance_sources, *instance_provenance])
    raw_descriptions = list(raw.get("descriptions") or [])
    descriptions = [_plain_text(str(value)) for value in raw_descriptions]
    description_index = next((index for index, value in enumerate(descriptions) if value), None)
    description = descriptions[description_index] if description_index is not None else None
    authors = _strings(
        item.get("fullName") for item in (raw.get("authors") or []) if isinstance(item, dict)
    )
    organizations = [
        {
            "id": item.get("id"),
            "legal_name": item.get("legalName"),
            "ror": [
                pid.get("value")
                for pid in (item.get("pids") or [])
                if isinstance(pid, dict) and str(pid.get("scheme", "")).upper() == "ROR"
            ],
        }
        for item in (raw.get("organizations") or [])
        if isinstance(item, dict)
    ]
    projects = [
        {
            "id": item.get("id"),
            "code": item.get("code"),
            "acronym": item.get("acronym"),
            "title": item.get("title"),
            "funder": item.get("funder"),
        }
        for item in (raw.get("projects") or [])
        if isinstance(item, dict)
    ]
    access_right_raw = raw.get("bestAccessRight") or {}
    access_right = access_right_raw.get("label") if isinstance(access_right_raw, dict) else None
    citation_impact = (raw.get("indicators") or {}).get("citationImpact") or {}
    citation_count = citation_impact.get("citationCount")
    if citation_count is not None:
        citation_count = float(citation_count)

    evidence: list[EvidenceClaim] = []

    def add_claim(
        field: str,
        pointer: str,
        value: Any,
        normalization: str = "identity",
    ) -> None:
        if value in (None, "", []):
            return
        evidence.append(
            _claim(
                record_id=record_id,
                field=field,
                json_pointer=pointer,
                value=value,
                source_url=source_url,
                retrieved_at=retrieved_at,
                normalization=normalization,
            )
        )

    add_claim("title", "/mainTitle", raw.get("mainTitle"))
    add_claim("product_type", "/type", raw.get("type"))
    add_claim("publication_date", "/publicationDate", raw.get("publicationDate"))
    for index, item in enumerate(raw_pids):
        if item.get("value"):
            add_claim(
                "pid",
                f"/pids/{index}",
                {"scheme": str(item.get("scheme", "")), "value": str(item["value"])},
                "selected_fields",
            )
    for instance_index, instance in enumerate(instances):
        for url_index, url in enumerate(instance.get("urls") or []):
            if isinstance(url, str) and url.startswith(("https://", "http://")):
                add_claim("public_url", f"/instances/{instance_index}/urls/{url_index}", url)
        add_claim("license", f"/instances/{instance_index}/license", instance.get("license"))
        instance_source = instance.get("collectedFrom")
        if isinstance(instance_source, dict):
            add_claim(
                "provenance_source",
                f"/instances/{instance_index}/collectedFrom/value",
                instance_source.get("value"),
            )
    for index, item in enumerate(collected):
        add_claim("provenance_source", f"/collectedFrom/{index}/value", item.get("value"))
    if description_index is not None:
        add_claim(
            "description",
            f"/descriptions/{description_index}",
            description,
            "html_to_text",
        )
    for index, item in enumerate(raw.get("authors") or []):
        if isinstance(item, dict):
            add_claim("author", f"/authors/{index}/fullName", item.get("fullName"))
    for index, organization in enumerate(organizations):
        add_claim(
            "organization",
            f"/organizations/{index}",
            organization,
            "selected_fields",
        )
    for index, project in enumerate(projects):
        add_claim("project", f"/projects/{index}", project, "selected_fields")
    add_claim("access_right", "/bestAccessRight/label", access_right)
    add_claim(
        "citation_count",
        "/indicators/citationImpact/citationCount",
        citation_count,
        "numeric_cast",
    )

    required = (
        spec.required_fields
        if spec
        else (
            "pid",
            "public_url",
            "license",
            "provenance",
            "description",
        )
    )
    present = {
        "pid": bool(pids),
        "public_url": bool(public_urls),
        "license": bool(licenses),
        "provenance": bool(provenance_sources),
        "description": bool(description),
    }
    missing_required = [name for name in required if not present.get(name, False)]

    return NormalizedRecord(
        record_id=record_id,
        product_type=raw.get("type"),
        title=raw.get("mainTitle"),
        publication_date=raw.get("publicationDate"),
        pids=pids,
        public_urls=public_urls,
        licenses=licenses,
        provenance_sources=provenance_sources,
        description=description,
        authors=authors,
        organizations=organizations,
        projects=projects,
        access_right=access_right,
        citation_count=citation_count,
        evidence=evidence,
        missing_required=missing_required,
        ready_for_follow_up=not missing_required,
        decision="pending",
    )
