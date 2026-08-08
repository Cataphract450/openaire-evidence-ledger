from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

ClaimKind = Literal["graph_fact", "model_synthesis", "missing", "needs_review"]
Decision = Literal["pending", "accepted", "rejected"]


@dataclass(frozen=True)
class QuestionSpec:
    id: str
    question: str
    search: str
    types: tuple[str, ...]
    from_publication_year: int
    access_rights: tuple[str, ...]
    sort_by: str = "relevance DESC"
    page_size: int = 10
    max_records: int = 8
    required_fields: tuple[str, ...] = (
        "pid",
        "public_url",
        "license",
        "provenance",
        "description",
    )
    default_decision: Decision = "pending"

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.question.strip() or not self.search.strip():
            raise ValueError("Question id, question and search must be non-empty")
        unsupported_types = sorted(
            set(self.types) - {"publication", "dataset", "software", "other"}
        )
        if unsupported_types:
            raise ValueError(f"Unsupported OpenAIRE product types: {', '.join(unsupported_types)}")
        if not self.access_rights:
            raise ValueError("At least one OpenAIRE access right is required")
        if not 1 <= self.page_size <= 100:
            raise ValueError("page_size must be between 1 and 100")
        if self.max_records < 1:
            raise ValueError("max_records must be positive")
        if self.default_decision != "pending":
            raise ValueError("Question configuration cannot pre-accept or pre-reject records")

    @classmethod
    def from_toml(cls, path: str | Path) -> QuestionSpec:
        source = Path(path)
        with source.open("rb") as handle:
            payload = tomllib.load(handle)
        review = payload.get("review", {})
        return cls(
            id=str(payload["id"]),
            question=str(payload["question"]),
            search=str(payload["search"]),
            types=tuple(str(item) for item in payload.get("types", ["publication"])),
            from_publication_year=int(payload["from_publication_year"]),
            access_rights=tuple(
                str(item) for item in payload.get("access_rights", ["Open Access"])
            ),
            sort_by=str(payload.get("sort_by", "relevance DESC")),
            page_size=int(payload.get("page_size", 10)),
            max_records=int(payload.get("max_records", 8)),
            required_fields=tuple(
                str(item)
                for item in review.get(
                    "required_fields",
                    ["pid", "public_url", "license", "provenance", "description"],
                )
            ),
            default_decision=str(review.get("default_decision", "pending")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvidenceClaim:
    claim_id: str
    record_id: str
    field: str
    json_pointer: str
    value: Any
    value_sha256: str
    source_url: str
    retrieved_at: str
    kind: ClaimKind = "graph_fact"
    normalization: str = "identity"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizedRecord:
    record_id: str
    product_type: str | None
    title: str | None
    publication_date: str | None
    pids: list[dict[str, str]]
    public_urls: list[str]
    licenses: list[str]
    provenance_sources: list[str]
    description: str | None
    authors: list[str]
    organizations: list[dict[str, Any]]
    projects: list[dict[str, Any]]
    access_right: str | None
    citation_count: float | None
    evidence: list[EvidenceClaim] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    ready_for_follow_up: bool = False
    decision: Decision = "pending"
    review_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["evidence"] = [claim.to_dict() for claim in self.evidence]
        return payload


@dataclass
class EvidencePack:
    schema_version: str
    generated_at: str
    status: Literal["draft", "released"]
    question: QuestionSpec
    api: dict[str, Any]
    mcp: dict[str, Any]
    records: list[NormalizedRecord]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "generated_at": self.generated_at,
            "status": self.status,
            "question": self.question.to_dict(),
            "api": self.api,
            "mcp": self.mcp,
            "records": [record.to_dict() for record in self.records],
            "warnings": self.warnings,
        }
