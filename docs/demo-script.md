# Demo script — target 2:20

Record only after a real Alien MCP trace is available. If access does not arrive, keep the MCP
segment explicitly marked `not_run`; do not simulate a successful call.

## 0:00–0:20 — Problem

**Screen:** report hero and question.

**Voice:**

“An evidence review often ends as a confident paragraph, but the reader cannot see which fields
came from a research graph, which were inferred, or what was missing. OpenAIRE Evidence Ledger
keeps that boundary visible.”

## 0:20–0:45 — Reproducible retrieval

**Screen:** `examples/question.toml`, then the manifest search section.

**Voice:**

“The question and documented Graph API filters are configuration. The tool searches publications,
datasets and software published since 2021, keeps one result from each available type, and hydrates
every shortlisted OpenAIRE entity directly. The checked example found publications and one dataset;
the software query returned zero, and the report says so rather than inventing one.”

## 0:45–1:15 — Missingness before scoring

**Screen:** top summary, dataset card with missing PID/licence, then a complete publication card.

**Voice:**

“Ready for follow-up is a deterministic metadata check: PID, public URL, explicit licence,
provenance and descriptive context. It is not a scientific quality score. Here the dataset is
topically useful but lacks two configured fields, so those gaps become a follow-up task.”

## 1:15–1:45 — Claim-level provenance

**Screen:** expand “Inspect field-level claims”; point to field, JSON pointer, Graph record link and
hash.

**Voice:**

“Every displayed value is bound to the exact OpenAIRE id, JSON pointer, entity URL, retrieval time
and value hash. A cached record whose hydration hash changes fails the build. A source URL that is
not the official OpenAIRE entity endpoint also fails before HTML is rendered.”

## 1:45–2:05 — MCP and human gate

**Screen:** MCP section, then `examples/decisions.json` and draft badge.

**Voice:**

“Alien MCP candidates remain advisory. The adapter accepts only tools captured from a real
`tools/list` response and re-checks every returned id against the direct Graph snapshot. Human
accept or reject decisions require a note. Until every record is reviewed, the package remains a
draft.”

## 2:05–2:20 — Reuse and honest limit

**Screen:** JSON, Markdown and HTML outputs; finish on the guardrails.

**Voice:**

“The result is portable JSON, Markdown and static HTML, with no account or server required for the
offline example. It is a transparent starting point for review—not a systematic review, scientific
verdict or automated policy recommendation.”

## Recording checklist

- Use a fresh live snapshot whose timestamp is visible in the manifest.
- Show a real Alien MCP run only if the access and tool schema are genuine.
- Keep tokens, headers, private endpoints, email addresses and browser profiles off screen.
- Demonstrate one failed integrity test or show the passing test name; do not expose private logs.
- Capture at 1600×900 or 1920×1080, 30 fps, with readable 125–150% terminal zoom.
- Keep the final public video under three minutes and add captions.
