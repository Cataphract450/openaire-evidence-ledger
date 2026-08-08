# OpenAIRE Evidence Ledger

**Evidence before narrative.** This small, dependency-free Python tool turns an OpenAIRE
Graph search into a human-reviewed evidence pack. Every displayed metadata field carries its
OpenAIRE record id, JSON pointer, retrieval URL, timestamp and value hash. Missing metadata stays
missing; it is never silently completed by a model.

The prototype was created for the 2026 OpenAIRE AI Hackathon (Theme B: Build). It applies one
lesson from CaseCaption — bind candidates to exact sources before asking a human to release a
package — without opening or copying the private CaseCaption codebase.

## Demo question

> Which open research outputs published since 2021 can help a public-sector innovation officer
> scope responsible AI in public administration, and which records are sufficiently documented
> for follow-up?

The output is a reproducible shortlist, **not** an answer to whether AI should be used in public
administration. A record is “ready for follow-up” only when the configured metadata fields are
present: PID, public URL, explicit licence, provenance source and descriptive context. That label
is about metadata completeness, not scientific quality.

## What it produces

- `evidence-pack.html` — a readable static report with expandable claim provenance;
- `evidence-pack.md` — a portable review document;
- `evidence-pack.json` — the complete normalized evidence ledger;
- `manifest.json` — query, API version, source snapshot hash, record ids and MCP status;
- an explicit human decision file, separate from source facts;
- a fail-visible Alien MCP adapter that accepts only real `tools/list` traces and cross-checks
  every returned OpenAIRE id against the Graph API snapshot.

## Quick start

Python 3.11+ is the only requirement.

```bash
python -m venv .venv
python -m pip install -e .

# Rebuild the checked-in example without network access
openaire-ledger build
openaire-ledger validate

# Refresh the source snapshot from the live OpenAIRE Graph API, then rebuild
openaire-ledger snapshot
openaire-ledger build

# Record an explicit human decision and rebuild
openaire-ledger decide \
  --record-id 'an_exact_openaire_id' \
  --decision accepted \
  --note 'Relevant enough for follow-up; metadata checked.'
openaire-ledger build
```

Open `examples/output/evidence-pack.html` in any browser. No server, API key or JavaScript build
step is needed.

## Pipeline

```text
question.toml
  ├─ optional Alien MCP candidate discovery
  └─ allowlisted OpenAIRE Graph v3 search
       → direct record hydration
       → deterministic normalization
       → field-level evidence claims
       → completeness checks
       → human accept / reject / pending
       → JSON + Markdown + static HTML
```

The API request uses documented OpenAIRE filters and retrieves each shortlisted record again from
`/graph/v3/research-products/{id}`. The evidence ledger points to that stable entity URL rather
than asking the reader to trust a generated paragraph.

## MCP status and safety boundary

The public Alien AI Gateway schemas are not documented. This repository therefore does **not**
invent names such as `search_openaire`. Until real hackathon access is received, the example
manifest says `not_run`. After access:

1. save a sanitized `tools/list` result and real calls in the shape documented in
   `examples/mcp/README.md`;
2. build with `--mcp-trace path/to/sanitized-trace.json`;
3. the adapter rejects calls to undeclared or unsafe tool names, publishes only candidate ids that
   exist in the directly fetched Graph records, and reports rejected candidates as a count;
4. only direct API values can become `graph_fact` claims.

The generated pack never copies prompt bodies, query strings, endpoints, unverified returned ids or
error messages from the trace. It keeps only allowlisted numeric/boolean/enumerated arguments,
verified public Graph ids, finite non-negative latency, redaction/rejection counts, and whether an
error was present.

Never commit tokens, authorization headers, private gateway URLs or unredacted user prompts.

## Evidence semantics

| Label | Meaning |
|---|---|
| `graph_fact` | Exact value normalized from a live or cached OpenAIRE Graph record |
| `missing` | Configured field is absent; no value is guessed |
| `model_synthesis` | Optional model-written grouping tied to verified record ids |
| `needs_review` | Candidate statement or record awaits a person |
| `accepted` / `rejected` / `pending` | Human decision, never a model decision |

The current renderer emits source facts and human decisions. It reserves the other claim labels so
future MCP/model output cannot be confused with Graph metadata.

## Tests

```bash
python -m unittest discover -s tests -v
```

The suite checks that nulls remain null, unknown human-decision ids fail, fabricated MCP ids are
not promoted to verified facts, model-labelled content cannot pass as a Graph fact, and a cached
fixture produces a valid pack.

## Limits

- This is not a systematic review and does not claim exhaustive recall.
- It verifies metadata provenance, not claims in an abstract or full text.
- It does not infer policy suitability, causality, legality or scientific quality.
- Citation counts are displayed only as source metadata, never as a ranking endorsement.
- Public URLs and licences are reported as Graph metadata; downstream reuse still requires the
  reader to inspect the source object's terms.
- A `draft` pack has pending human decisions. `released` requires at least one accepted record and
  no pending records.

See [`docs/submission-story.md`](docs/submission-story.md) for the short hackathon narrative and
[`docs/architecture.md`](docs/architecture.md) for trust boundaries. The final 79-second walkthrough
is available as a [captioned MP4](docs/openaire-evidence-ledger-demo-2026.mp4), with matching
[English captions](docs/openaire-evidence-ledger-demo-2026-en.srt) and the exact
[script and reproduction evidence](docs/demo-script.md).

The Pages workflow publishes stable public aliases for the
[MP4](https://cataphract450.github.io/openaire-evidence-ledger/openaire-evidence-ledger-demo.mp4)
and [English SRT](https://cataphract450.github.io/openaire-evidence-ledger/openaire-evidence-ledger-demo-en.srt).

## Attribution and licences

Metadata is from the [OpenAIRE Graph](https://graph.openaire.eu/), reused under CC BY 4.0. Cite:
Manghi P. et al. (2022), *OpenAIRE Research Graph Dataset*,
[doi:10.5281/zenodo.3516917](https://doi.org/10.5281/zenodo.3516917).

Changes made to the sample metadata: query-filtered and type-stratified selection, selected-field
normalization, HTML-to-text description cleanup, report formatting, provenance pointers and value
hashes. The original Graph records remain linked claim by claim.

- source code: Apache License 2.0 (`LICENSE`);
- documentation, generated sample reports, demo video, narration and captions authored in this
  repository: CC BY 4.0
  (`LICENSE-DOCS.md`);
- upstream OpenAIRE metadata keeps its CC BY 4.0 attribution and provenance.

OpenAIRE Evidence Ledger is an independent hackathon prototype. It is not endorsed by OpenAIRE,
the European Commission or OpenAI.
