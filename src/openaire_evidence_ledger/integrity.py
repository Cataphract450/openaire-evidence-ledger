from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any
from urllib.parse import unquote, urlsplit

OFFICIAL_API_HOST = "api.openaire.eu"
OFFICIAL_API_PREFIX = "/graph/v3/research-products/"


def is_timezone_aware_timestamp(value: Any) -> bool:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def canonical_json_sha256(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def evidence_claim_id(record_id: str, json_pointer: str, value_sha256: str) -> str:
    seed = f"{record_id}\n{json_pointer}\n{value_sha256}".encode()
    return hashlib.sha256(seed).hexdigest()[:20]


def validate_graph_entity_url(record_id: str, source_url: str) -> None:
    parsed = urlsplit(source_url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != OFFICIAL_API_HOST
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith(OFFICIAL_API_PREFIX)
    ):
        raise ValueError(f"Invalid OpenAIRE entity source URL for {record_id}")
    encoded_id = parsed.path[len(OFFICIAL_API_PREFIX) :]
    if not encoded_id or "/" in encoded_id or unquote(encoded_id) != record_id:
        raise ValueError(f"OpenAIRE entity source URL does not match record id {record_id}")
