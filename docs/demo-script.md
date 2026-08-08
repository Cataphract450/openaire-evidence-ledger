# Demo script — final 79-second walkthrough

This script matches `openaire-evidence-ledger-demo-2026-en.srt` and the released evidence pack at
<https://cataphract450.github.io/openaire-evidence-ledger/>. The video uses only public OpenAIRE
metadata and a sanitized local validation result.

Alien MCP remains explicitly `not_run`: access and legal clarification are pending, and no MCP
tool name, trace or success is simulated.

## Storyboard and narration

| Time | Screen | Narration |
|---|---|---|
| 00:00–00:10 | Public report hero: released status, eight records, six complete metadata sets and 144 claims | “Evidence reviews can sound confident while hiding what came from the source, what was inferred, and what was missing. This ledger keeps the boundary visible.” |
| 00:10–00:18 | Released-review summary | “The public report is released: eight hydrated OpenAIRE records and one hundred forty-four source-bound claims answer one public-sector question.” |
| 00:18–00:29 | Accepted Quebec dataset with missing PID and licence | “Six records pass a deterministic metadata-completeness gate. The Quebec dataset was accepted, while its missing persistent identifier and explicit licence stay visible.” |
| 00:29–00:39 | Expanded field-level claim table | “Every displayed field points to the exact OpenAIRE record and JSON pointer, plus its entity URL, retrieval time, and SHA-256 value hash.” |
| 00:39–00:50 | Accepted and rejected records with written human-review notes | “Metadata completeness is not scientific quality. Human judgment stays separate: five accepted, three rejected, none pending. Every decision has a written rationale.” |
| 00:50–01:00 | Sanitized output from the real local test and validation commands | “The checked snapshot builds JSON, Markdown, static HTML, and a manifest. Twenty-six tests pass, and the released pack validates.” |
| 01:00–01:10 | Public report footer | “Alien MCP has not run because access and legal clarification remain pending. The report says not run; no tool, trace, or success is simulated.” |
| 01:10–01:19 | Closing card with formats, public URL and trust boundary | “This is a reproducible starting point for human review, not a systematic review, scientific verdict, or automated policy recommendation.” |

## Reproduction evidence

After the README's editable-install setup step, the terminal card reproduces the successful
commands without exposing a username or local filesystem path:

```text
python -m unittest discover -s tests -q
Ran 26 tests in 0.140s
OK

python -m openaire_evidence_ledger validate examples/output/evidence-pack.json
Valid evidence pack: examples/output/evidence-pack.json
```

The public-page captures were made in a fresh, non-persistent browser session at 1600×900. The
page reported no browser console errors or warnings.

## Public files

- narrated, caption-burned video: `docs/openaire-evidence-ledger-demo-2026.mp4`;
- matching English sidecar captions: `docs/openaire-evidence-ledger-demo-2026-en.srt`.

The Pages workflow copies these versioned source assets to stable public paths:

- <https://cataphract450.github.io/openaire-evidence-ledger/openaire-evidence-ledger-demo.mp4>;
- <https://cataphract450.github.io/openaire-evidence-ledger/openaire-evidence-ledger-demo-en.srt>.

Both are authored project materials covered by `LICENSE-DOCS.md` under CC BY 4.0. OpenAIRE
metadata retains its upstream CC BY 4.0 attribution.

## Honest limits shown in the video

- the shortlist is reproducible but not systematic or exhaustive;
- metadata completeness is not scientific quality;
- human decisions are separate from source facts;
- Alien MCP is `not_run`;
- the prototype does not make an automated policy recommendation.
