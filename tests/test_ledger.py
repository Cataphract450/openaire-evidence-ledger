from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from openaire_evidence_ledger.client import ApiResponse
from openaire_evidence_ledger.integrity import canonical_json_sha256
from openaire_evidence_ledger.mcp import verify_mcp_trace
from openaire_evidence_ledger.models import QuestionSpec
from openaire_evidence_ledger.normalize import normalize_record
from openaire_evidence_ledger.pack import build_pack, snapshot_live
from openaire_evidence_ledger.render import render_html, render_markdown, write_outputs
from openaire_evidence_ledger.review import apply_decisions
from openaire_evidence_ledger.validate import validate_pack

SOURCE_URL = "https://api.openaire.eu/graph/v3/research-products/doi_dedup___%3A%3Aabc123"


def complete_record() -> dict:
    return {
        "id": "doi_dedup___::abc123",
        "type": "publication",
        "mainTitle": "Responsible AI in public administration",
        "publicationDate": "2024-05-01",
        "pids": [{"scheme": "doi", "value": "10.1234/example"}],
        "descriptions": ["<p>A source-backed abstract.</p>"],
        "bestAccessRight": {"label": "OPEN"},
        "authors": [{"fullName": "Ada Example"}],
        "organizations": [],
        "projects": [],
        "collectedFrom": [{"key": "source", "value": "Repository A"}],
        "instances": [
            {
                "urls": ["https://example.org/paper"],
                "license": "CC BY",
                "collectedFrom": {"key": "source", "value": "Repository A"},
            }
        ],
        "indicators": {"citationImpact": {"citationCount": 3}},
    }


def spec() -> QuestionSpec:
    return QuestionSpec(
        id="test",
        question="Test question?",
        search="test",
        types=("publication",),
        from_publication_year=2021,
        access_rights=("Open Access",),
    )


def fixture(raw: dict | None = None) -> dict:
    raw = raw or complete_record()
    return {
        "schema_version": "1.0",
        "retrieved_at": "2026-08-08T00:00:00+00:00",
        "api_version": "v3",
        "base_url": "https://api.openaire.eu/graph/v3",
        "search": {"request_url": "https://api.openaire.eu/graph/v3/research-products"},
        "hydration": [
            {
                "record_id": raw["id"],
                "request_url": SOURCE_URL,
                "sha256": canonical_json_sha256(raw),
            }
        ],
        "records": [raw],
    }


class NormalizeTests(unittest.TestCase):
    def test_question_configuration_rejects_unknown_product_types(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unsupported OpenAIRE product types"):
            QuestionSpec(
                id="bad",
                question="Bad question?",
                search="query",
                types=("blog",),
                from_publication_year=2021,
                access_rights=("Open Access",),
            )

    def test_question_configuration_cannot_pre_accept_records(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot pre-accept"):
            QuestionSpec(
                id="bad-review",
                question="Bad review?",
                search="query",
                types=("publication",),
                from_publication_year=2021,
                access_rights=("Open Access",),
                default_decision="accepted",  # type: ignore[arg-type]
            )

    def test_nulls_remain_missing_instead_of_becoming_guesses(self) -> None:
        raw = complete_record()
        raw["pids"] = None
        raw["descriptions"] = None
        raw["instances"] = []
        raw["collectedFrom"] = None
        record = normalize_record(raw, source_url=SOURCE_URL, spec=spec())
        self.assertIsNone(record.description)
        self.assertEqual(record.pids, [])
        self.assertFalse(record.ready_for_follow_up)
        self.assertEqual(
            record.missing_required,
            ["pid", "public_url", "license", "provenance", "description"],
        )
        claim_fields = {claim.field for claim in record.evidence}
        self.assertNotIn("description", claim_fields)
        self.assertNotIn("pid", claim_fields)

    def test_complete_record_has_source_bound_claims(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        self.assertTrue(record.ready_for_follow_up)
        self.assertTrue(record.evidence)
        self.assertTrue(all(claim.kind == "graph_fact" for claim in record.evidence))
        self.assertTrue(all(claim.source_url == SOURCE_URL for claim in record.evidence))
        self.assertTrue(all(claim.json_pointer.startswith("/") for claim in record.evidence))
        pointers = {claim.json_pointer for claim in record.evidence}
        self.assertIn("/pids/0", pointers)
        self.assertIn("/instances/0/urls/0", pointers)
        self.assertIn("/instances/0/license", pointers)
        description = next(claim for claim in record.evidence if claim.field == "description")
        self.assertEqual(description.normalization, "html_to_text")


class GateTests(unittest.TestCase):
    def test_non_pending_decision_requires_a_human_note(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        with self.assertRaisesRegex(ValueError, "human review note"):
            apply_decisions(
                [record],
                {record.record_id: {"decision": "accepted", "note": ""}},
            )

    def test_unknown_human_decision_id_fails(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        with self.assertRaisesRegex(ValueError, "unknown OpenAIRE ids"):
            apply_decisions(
                [record],
                {"invented::id": {"decision": "accepted", "note": "should fail"}},
            )

    def test_fabricated_mcp_id_is_rejected_not_promoted(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        trace = {
            "server": "test",
            "tools": [{"name": "real_tool_from_tools_list", "inputSchema": {}}],
            "calls": [
                {
                    "tool": "real_tool_from_tools_list",
                    "arguments": {},
                    "returned_record_ids": [record.record_id, "fabricated::id"],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.json"
            path.write_text(json.dumps(trace), encoding="utf-8")
            result = verify_mcp_trace(path, [record])
        self.assertEqual(result["verified_candidate_ids"], [record.record_id])
        self.assertEqual(result["rejected_candidate_count"], 1)
        self.assertEqual(result["calls"][0]["verified_record_ids"], [record.record_id])
        self.assertEqual(result["calls"][0]["rejected_candidate_count"], 1)
        self.assertNotIn("fabricated::id", json.dumps(result))

    def test_mcp_trace_redacts_credentials_and_server_urls(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        trace = {
            "server": "https://private.example.invalid/gateway",
            "tools": [{"name": "declared", "inputSchema": {}}],
            "calls": [
                {
                    "tool": "declared",
                    "arguments": {
                        "api_token": "secret-value",
                        "nested": {"authorization": "Bearer auth-secret-777"},
                        "private_url": "https://private.example.invalid/mcp?token=abc",
                        "public_url": "https://api.openaire.eu/graph/v3?token=abc",
                        "prompt": "private user prompt",
                        "query": "private medical record",
                        "limit": 25,
                        "type": "publication",
                    },
                    "returned_record_ids": [
                        record.record_id,
                        "private medical record token=TOPSECRET",
                    ],
                    "latency_ms": "https://private.invalid/?token=TOPSECRET",
                    "error": "upstream said Bearer another-secret expired",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.json"
            path.write_text(json.dumps(trace), encoding="utf-8")
            result = verify_mcp_trace(path, [record])
        self.assertEqual(result["server"], "Alien AI Gateway")
        arguments = result["calls"][0]["arguments"]
        self.assertEqual(arguments["safe_values"], {"limit": 25, "type": "publication"})
        self.assertEqual(arguments["redacted_argument_count"], 6)
        self.assertEqual(arguments["total_argument_count"], 8)
        call = result["calls"][0]
        self.assertEqual(call["verified_record_ids"], [record.record_id])
        self.assertEqual(call["rejected_candidate_count"], 1)
        self.assertIsNone(call["latency_ms"])
        self.assertTrue(call["error_present"])
        serialized = json.dumps(result)
        for forbidden in (
            "secret-value",
            "auth-secret-777",
            "private.example.invalid",
            "private.invalid",
            "private user prompt",
            "private medical record",
            "another-secret",
            "TOPSECRET",
        ):
            self.assertNotIn(forbidden, serialized)

    def test_mcp_trace_preserves_only_valid_latency(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        trace = {
            "server": "test",
            "tools": [{"name": "declared", "inputSchema": {}}],
            "calls": [
                {
                    "tool": "declared",
                    "arguments": {},
                    "returned_record_ids": [record.record_id],
                    "latency_ms": 123.5,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.json"
            path.write_text(json.dumps(trace), encoding="utf-8")
            result = verify_mcp_trace(path, [record])
        self.assertEqual(result["calls"][0]["latency_ms"], 123.5)

    def test_mcp_trace_redacts_non_object_and_non_finite_arguments(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        traces = [
            (
                "private prompt body",
                {"safe_values": {}, "redacted_argument_count": 1, "total_argument_count": 1},
            ),
            (
                {"limit": float("nan"), "page": -1},
                {"safe_values": {}, "redacted_argument_count": 2, "total_argument_count": 2},
            ),
        ]
        for raw_arguments, expected in traces:
            with self.subTest(arguments=raw_arguments):
                trace = {
                    "server": "test",
                    "tools": [{"name": "declared", "inputSchema": {}}],
                    "calls": [
                        {
                            "tool": "declared",
                            "arguments": raw_arguments,
                            "returned_record_ids": [record.record_id],
                        }
                    ],
                }
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "trace.json"
                    path.write_text(json.dumps(trace), encoding="utf-8")
                    result = verify_mcp_trace(path, [record])
                self.assertEqual(result["calls"][0]["arguments"], expected)
                self.assertNotIn("private prompt body", json.dumps(result))

    def test_unsafe_mcp_tool_name_fails_closed(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        unsafe_name = "https://private.invalid/?token=TOPSECRET"
        trace = {
            "server": "test",
            "tools": [{"name": unsafe_name, "inputSchema": {}}],
            "calls": [{"tool": unsafe_name, "arguments": {}, "returned_record_ids": []}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.json"
            path.write_text(json.dumps(trace), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unsafe tool name"):
                verify_mcp_trace(path, [record])

    def test_undeclared_mcp_tool_fails(self) -> None:
        record = normalize_record(complete_record(), source_url=SOURCE_URL, spec=spec())
        trace = {
            "server": "test",
            "tools": [{"name": "declared", "inputSchema": {}}],
            "calls": [{"tool": "invented", "arguments": {}, "returned_record_ids": []}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.json"
            path.write_text(json.dumps(trace), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "absent from tools/list"):
                verify_mcp_trace(path, [record])


class PackTests(unittest.TestCase):
    def test_missing_or_naive_source_timestamp_fails(self) -> None:
        missing = fixture()
        missing.pop("retrieved_at")
        with self.assertRaisesRegex(ValueError, "retrieved_at"):
            build_pack(spec(), missing)

        naive = fixture()
        naive["retrieved_at"] = "2026-08-08T00:00:00"
        with self.assertRaisesRegex(ValueError, "retrieved_at"):
            build_pack(spec(), naive)

    def test_tampered_cached_record_fails_hydration_hash(self) -> None:
        source_fixture = fixture()
        source_fixture["records"][0]["mainTitle"] = "Tampered after snapshot"
        with self.assertRaisesRegex(ValueError, "hydration hash mismatch"):
            build_pack(spec(), source_fixture)

    def test_non_openaire_hydration_url_fails_before_render(self) -> None:
        source_fixture = fixture()
        source_fixture["hydration"][0]["request_url"] = "javascript:alert(document.domain)"
        with self.assertRaisesRegex(ValueError, "Invalid OpenAIRE entity source URL"):
            build_pack(spec(), source_fixture)

    def test_cached_fixture_builds_a_valid_draft(self) -> None:
        pack = build_pack(spec(), fixture())
        payload = pack.to_dict()
        self.assertEqual(pack.status, "draft")
        self.assertEqual(pack.mcp["status"], "not_run")
        self.assertEqual(validate_pack(payload), [])

    def test_manifest_hashes_every_rendered_evidence_file(self) -> None:
        pack = build_pack(spec(), fixture())
        with tempfile.TemporaryDirectory() as directory:
            write_outputs(pack, directory)
            manifest = json.loads((Path(directory) / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(
                set(manifest["files"]),
                {"evidence-pack.json", "evidence-pack.md", "evidence-pack.html"},
            )
            for name, metadata in manifest["files"].items():
                content = (Path(directory) / name).read_bytes()
                self.assertEqual(metadata["sha256"], hashlib.sha256(content).hexdigest())
                self.assertEqual(metadata["bytes"], len(content))

    def test_markdown_neutralizes_untrusted_metadata_markup(self) -> None:
        raw = complete_record()
        raw["mainTitle"] = "<script>alert(1)</script> [click](javascript:alert(2))"
        raw["collectedFrom"] = [{"key": "source", "value": "# forged heading"}]
        raw["instances"][0]["collectedFrom"] = {
            "key": "source",
            "value": "# forged heading",
        }
        markdown = render_markdown(build_pack(spec(), fixture(raw)))
        self.assertNotIn("<script>", markdown)
        self.assertNotIn("[click](javascript:alert(2))", markdown)
        self.assertNotIn("\n# forged heading", markdown)
        self.assertIn("&lt;script&gt;", markdown)
        self.assertIn(r"\[click\]\(javascript:alert\(2\)\)", markdown)

    def test_html_displays_and_escapes_human_review_note(self) -> None:
        record_id = complete_record()["id"]
        decision_payload = {
            "schema_version": "1.0",
            "decisions": {
                record_id: {
                    "decision": "accepted",
                    "note": "Reviewed <img src=x onerror=alert(1)> by a person.",
                }
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "decisions.json"
            path.write_text(json.dumps(decision_payload), encoding="utf-8")
            html = render_html(build_pack(spec(), fixture(), decisions_path=path))

        self.assertIn("<strong>Human review:</strong>", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertNotIn("<img src=x onerror=alert(1)>", html)
        self.assertIn('<link rel="icon" href="data:,">', html)

    def test_model_content_cannot_validate_as_graph_fact(self) -> None:
        pack = build_pack(spec(), fixture())
        payload = deepcopy(pack.to_dict())
        payload["records"][0]["evidence"][0]["kind"] = "model_synthesis"
        errors = validate_pack(payload)
        self.assertTrue(any("kind must be graph_fact" in error for error in errors))

    def test_validator_rejects_unverified_mcp_ids_and_unsafe_latency(self) -> None:
        pack = build_pack(spec(), fixture())
        payload = deepcopy(pack.to_dict())
        payload["mcp"] = {
            "status": "verified",
            "server": "Alien AI Gateway",
            "tools": ["declared"],
            "calls": [
                {
                    "tool": "declared",
                    "arguments": {"safe_values": {}},
                    "verified_record_ids": ["private medical record token=TOPSECRET"],
                    "rejected_candidate_count": 0,
                    "latency_ms": float("inf"),
                    "error_present": False,
                }
            ],
            "verified_candidate_ids": ["private medical record token=TOPSECRET"],
            "rejected_candidate_count": 0,
            "note": "Synthetic adversarial test.",
        }
        errors = validate_pack(payload)
        self.assertTrue(any("id absent from records" in error for error in errors))
        self.assertTrue(any("latency_ms must be finite" in error for error in errors))

    def test_validator_rejects_claims_in_not_run_mcp_marker(self) -> None:
        pack = build_pack(spec(), fixture())
        payload = deepcopy(pack.to_dict())
        payload["mcp"]["server"] = "Alien AI Gateway"
        payload["mcp"]["rejected_candidate_count"] = 1
        errors = validate_pack(payload)
        self.assertTrue(any("mcp.not_run must not claim" in error for error in errors))

    def test_validator_detects_tampered_claim_value_hash_and_id(self) -> None:
        pack = build_pack(spec(), fixture())
        payload = deepcopy(pack.to_dict())
        claim = payload["records"][0]["evidence"][0]
        claim["value"] = "tampered"
        errors = validate_pack(payload)
        self.assertTrue(any("value_sha256 does not match" in error for error in errors))

        claim["value_sha256"] = canonical_json_sha256(claim["value"])
        errors = validate_pack(payload)
        self.assertTrue(any("claim_id does not match" in error for error in errors))

    def test_validator_detects_mismatched_source_status_and_time(self) -> None:
        pack = build_pack(spec(), fixture())
        payload = deepcopy(pack.to_dict())
        payload["status"] = "released"
        payload["generated_at"] = "not-a-time"
        payload["records"][0]["evidence"][0]["source_url"] = (
            "https://api.openaire.eu/graph/v3/research-products/different"
        )
        errors = validate_pack(payload)
        self.assertTrue(any("status must be draft" in error for error in errors))
        self.assertTrue(any("generated_at" in error for error in errors))
        self.assertTrue(any("source_url must match" in error for error in errors))

    def test_explicit_human_decision_can_release_pack(self) -> None:
        decision_payload = {
            "schema_version": "1.0",
            "decisions": {
                complete_record()["id"]: {
                    "decision": "accepted",
                    "note": "Metadata inspected by a human reviewer for the sample release.",
                }
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "decisions.json"
            path.write_text(json.dumps(decision_payload), encoding="utf-8")
            pack = build_pack(spec(), fixture(), decisions_path=path)
        self.assertEqual(pack.status, "released")
        self.assertEqual(validate_pack(pack.to_dict()), [])

    def test_type_stratified_snapshot_keeps_available_dataset(self) -> None:
        publication_one = complete_record()
        publication_two = deepcopy(publication_one)
        publication_two["id"] = "doi_dedup___::second"
        publication_two["mainTitle"] = "Second publication"
        dataset = deepcopy(publication_one)
        dataset["id"] = "dataset_______::one"
        dataset["type"] = "dataset"
        dataset["mainTitle"] = "Public administration AI dataset"

        class FakeClient:
            base_url = "https://api.openaire.eu/graph/v3"

            def search_products(self, query_spec: QuestionSpec) -> ApiResponse:
                if len(query_spec.types) > 1:
                    results = [publication_one, publication_two]
                    scope = "combined"
                elif query_spec.types == ("publication",):
                    results = [publication_one]
                    scope = "publication"
                elif query_spec.types == ("dataset",):
                    results = [dataset]
                    scope = "dataset"
                else:
                    results = []
                    scope = "software"
                return ApiResponse(
                    data={"header": {"numFound": len(results)}, "results": results},
                    request_url=f"https://api.openaire.eu/{scope}",
                    elapsed_ms=1,
                )

            def fetch_product(self, record_id: str) -> ApiResponse:
                records = {
                    publication_one["id"]: publication_one,
                    publication_two["id"]: publication_two,
                    dataset["id"]: dataset,
                }
                return ApiResponse(
                    data=records[record_id],
                    request_url=(
                        "https://api.openaire.eu/graph/v3/research-products/"
                        + record_id.replace("::", "%3A%3A")
                    ),
                    elapsed_ms=1,
                )

        multi_spec = QuestionSpec(
            id="stratified",
            question="Question?",
            search="query",
            types=("publication", "dataset", "software"),
            from_publication_year=2021,
            access_rights=("Open Access",),
            max_records=3,
        )
        snapshot = snapshot_live(multi_spec, client=FakeClient())  # type: ignore[arg-type]
        self.assertEqual(
            [record["id"] for record in snapshot["records"]],
            [publication_one["id"], dataset["id"], publication_two["id"]],
        )
        self.assertEqual(
            [item["scope"] for item in snapshot["searches"]],
            ["combined", "type:publication", "type:dataset", "type:software"],
        )


if __name__ == "__main__":
    unittest.main()
