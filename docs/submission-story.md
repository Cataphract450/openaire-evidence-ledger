# Submission story — OpenAIRE Evidence Ledger

## The question

Evidence reviews often end as polished prose, while the decision-maker cannot see which fields
came from the research graph, which were inferred, and which were simply missing. For a public
sector team scoping responsible AI, that distinction matters before anyone treats a shortlist as
decision-ready.

We asked: *Which open research outputs published since 2021 can help a public-sector innovation
officer scope responsible AI in public administration, and which records are sufficiently
documented for follow-up?*

## The journey

OpenAIRE already provides the connected metadata needed for a useful first pass: publications,
datasets, software, persistent identifiers, access rights, licences, source provenance,
organizations and funded projects. The challenge was not to create another literature chatbot.
It was to keep the evidence boundary visible after search results become a report.

The prototype performs a documented Graph API v3 query, hydrates each shortlisted entity, and
normalizes only explicit fields. Every displayed value becomes a small evidence claim containing
the OpenAIRE id, JSON pointer, source URL, retrieval timestamp and SHA-256 value hash. A
deterministic rule then reports whether the metadata needed for follow-up is present: PID, public
URL, explicit licence, provenance and descriptive context. It is intentionally called metadata
completeness, not relevance or scientific quality.

The same source-bound pattern came from building CaseCaption, a private document-scenario product:
first bind proposed values to exact evidence, then let a person accept or reject them before a
package is released. No private CaseCaption source code, data or infrastructure is included here;
this is a new dependency-free implementation for open research metadata.

## The insight

Missingness is useful evidence. A smooth AI summary can hide that a record lacks a licence,
resolvable identifier, public URL or descriptive context. Showing those gaps separately from the
subject matter gives reviewers a practical follow-up queue without pretending to evaluate the
underlying science.

MCP output is kept on the advisory side of that boundary. The adapter accepts only a real captured
`tools/list` schema, records sanitized call metadata, and treats returned ids as candidates. Every
id and every field used in a `graph_fact` is checked against a direct OpenAIRE Graph response. The
repository currently states `not_run` until real Alien AI Gateway access is available; it does not
invent tool names or a successful trace.

## What can be reused

The question and filters are configuration, while the ledger and report format are generic. A new
topic can reuse the same flow:

1. define a reproducible OpenAIRE query;
2. retrieve and hydrate Graph records;
3. bind fields to claim-level provenance;
4. choose a fit-for-purpose completeness checklist;
5. make human decisions explicit;
6. export interoperable JSON, Markdown and static HTML.

The cached CC-BY fixture and standard-library-only code make the result runnable without accounts,
credentials or a hosted demo. A live refresh uses the public Graph API. The final Alien MCP trace
will be added after hackathon access is issued.

## Honest limits

This prototype is not a systematic review, does not read full text unless full text is explicitly
added later, and does not verify scientific conclusions, causality, legality or policy suitability.
Citation indicators remain metadata rather than quality scores. The generated pack is a
transparent starting point for a human review, not an automated policy recommendation.
