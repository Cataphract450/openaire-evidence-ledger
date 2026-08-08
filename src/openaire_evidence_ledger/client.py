from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .models import QuestionSpec

DEFAULT_BASE_URL = "https://api.openaire.eu/graph/v3"
USER_AGENT = "OpenAIRE-Evidence-Ledger/0.1 (+https://github.com/Cataphract450)"


class OpenAIREError(RuntimeError):
    """Raised when a Graph API request cannot be completed safely."""


@dataclass(frozen=True)
class ApiResponse:
    data: dict[str, Any]
    request_url: str
    elapsed_ms: int


def _logical_or(values: tuple[str, ...]) -> str:
    if not values:
        raise ValueError("At least one value is required")
    if len(values) == 1:
        return values[0]
    quoted = " OR ".join(f'"{value}"' for value in values)
    return f"({quoted})"


class OpenAIREClient:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: float = 30.0,
        retries: int = 2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.retries = retries

    def search_products(self, spec: QuestionSpec) -> ApiResponse:
        params = {
            "search": spec.search,
            "type": _logical_or(spec.types),
            "fromPublicationYear": str(spec.from_publication_year),
            "accessRightLabel": _logical_or(spec.access_rights),
            "sortBy": spec.sort_by,
            "pageSize": str(spec.page_size),
        }
        return self._get_json("research-products", params)

    def fetch_product(self, record_id: str) -> ApiResponse:
        encoded_id = quote(record_id, safe="")
        return self._get_json(f"research-products/{encoded_id}")

    def _get_json(
        self,
        endpoint: str,
        params: dict[str, str] | None = None,
    ) -> ApiResponse:
        query = f"?{urlencode(params)}" if params else ""
        request_url = f"{self.base_url}/{endpoint}{query}"
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            started = time.monotonic()
            request = Request(
                request_url,
                headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            )
            try:
                with urlopen(request, timeout=self.timeout_seconds) as response:  # noqa: S310
                    data = json.loads(response.read().decode("utf-8"))
                if not isinstance(data, dict):
                    raise OpenAIREError(f"Unexpected JSON shape from {request_url}")
                elapsed_ms = round((time.monotonic() - started) * 1000)
                return ApiResponse(data=data, request_url=request_url, elapsed_ms=elapsed_ms)
            except HTTPError as exc:
                last_error = exc
                retryable = exc.code == 429 or 500 <= exc.code < 600
                if not retryable or attempt >= self.retries:
                    break
                retry_after = exc.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 0.5 * (2**attempt)
                time.sleep(min(delay, 5.0))
            except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt >= self.retries:
                    break
                time.sleep(0.5 * (2**attempt))
        raise OpenAIREError(f"Graph API request failed: {request_url}: {last_error}")
