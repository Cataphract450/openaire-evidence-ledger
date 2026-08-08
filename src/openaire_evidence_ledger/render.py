from __future__ import annotations

import hashlib
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import quote

from .models import EvidencePack, NormalizedRecord

_MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-!|>])")


def _markdown_text(value: object) -> str:
    """Render untrusted metadata as one inert Markdown text line."""

    text = " ".join(str(value).replace("\r", "\n").splitlines())
    return _MARKDOWN_SPECIAL.sub(r"\\\1", escape(text, quote=False))


def _markdown_code(value: object) -> str:
    """Render a value inside a code span without allowing a closing fence."""

    text = " ".join(str(value).replace("\r", "\n").splitlines())
    return f"`{escape(text, quote=False).replace('`', '&#96;')}`"


def _markdown_link_url(value: object) -> str:
    """Keep validated URLs inert inside Markdown link destinations."""

    return quote(str(value), safe=":/?&=%#@+~,._-")


def _primary_pid(record: NormalizedRecord) -> str:
    if not record.pids:
        return "Missing"
    pid = record.pids[0]
    return f"{pid.get('scheme', 'pid')}: {pid.get('value', '')}"


def render_markdown(pack: EvidencePack) -> str:
    ready = sum(record.ready_for_follow_up for record in pack.records)
    lines = [
        "# OpenAIRE Evidence Ledger",
        "",
        f"**Status:** {pack.status.upper()} · **Generated:** {pack.generated_at}",
        "",
        f"> {_markdown_text(pack.question.question)}",
        "",
        f"{len(pack.records)} records inspected; {ready} have every configured follow-up field.",
        "",
        "## Guardrails",
        "",
    ]
    lines.extend(f"- {_markdown_text(warning)}" for warning in pack.warnings)
    lines.extend(["", "## Records", ""])
    for index, record in enumerate(pack.records, start=1):
        lines.extend(
            [
                f"### {index}. {_markdown_text(record.title or 'Untitled record')}",
                "",
                f"- **OpenAIRE id:** {_markdown_code(record.record_id)}",
                f"- **Type / date:** {_markdown_text(record.product_type or 'Unknown')} / "
                f"{_markdown_text(record.publication_date or 'Unknown')}",
                f"- **PID:** {_markdown_text(_primary_pid(record))}",
                f"- **Access / license:** {_markdown_text(record.access_right or 'Unknown')} / "
                f"{_markdown_text(', '.join(record.licenses) or 'Missing')}",
                f"- **Provenance:** {_markdown_text(', '.join(record.provenance_sources) or 'Missing')}",
                f"- **Follow-up fields:** "
                f"{_markdown_text('complete' if record.ready_for_follow_up else 'missing ' + ', '.join(record.missing_required))}",
                f"- **Human decision:** {_markdown_text(record.decision)}",
            ]
        )
        if record.review_note:
            lines.append(f"- **Review note:** {_markdown_text(record.review_note)}")
        if record.public_urls:
            lines.append(f"- **Public URL:** {_markdown_text(record.public_urls[0])}")
        if record.description:
            description = record.description
            if len(description) > 600:
                description = f"{description[:597].rstrip()}…"
            lines.extend(["", _markdown_text(description)])
        lines.extend(["", "<details><summary>Claim-level provenance</summary>", ""])
        for claim in record.evidence:
            lines.append(
                f"- {_markdown_code(claim.field)} ← {_markdown_code(claim.json_pointer)} · "
                f"[Graph record]({_markdown_link_url(claim.source_url)}) · "
                f"{_markdown_code(claim.value_sha256[:12])}"
            )
        lines.extend(["", "</details>", ""])
    lines.extend(
        [
            "## MCP verification",
            "",
            f"Status: **{pack.mcp.get('status', 'unknown')}**.",
            "",
            _markdown_text(pack.mcp.get("note", "")),
            "",
            "## Attribution",
            "",
            "Metadata comes from the [OpenAIRE Graph](https://graph.openaire.eu/) and is "
            "reused under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
            "Changes made: query-filtered selection, selected-field normalization, HTML-to-text "
            "description cleanup, report formatting, provenance pointers and value hashes. "
            "Dataset citation: "
            "[OpenAIRE Research Graph Dataset](https://doi.org/10.5281/zenodo.3516917).",
            "",
        ]
    )
    return "\n".join(lines)


def _record_card(record: NormalizedRecord) -> str:
    badges = [record.product_type or "unknown", record.publication_date or "unknown date"]
    if record.licenses:
        badges.append(record.licenses[0])
    if record.ready_for_follow_up:
        badges.append("follow-up fields complete")
    badge_html = "".join(f"<span class='badge'>{escape(item)}</span>" for item in badges)
    missing = (
        "None"
        if not record.missing_required
        else ", ".join(escape(value) for value in record.missing_required)
    )
    provenance_rows = "".join(
        "<tr>"
        f"<td>{escape(claim.field)}</td>"
        f"<td><code>{escape(claim.json_pointer)}</code></td>"
        f"<td><a href='{escape(claim.source_url)}'>Graph record</a></td>"
        f"<td><code>{claim.value_sha256[:12]}</code></td>"
        "</tr>"
        for claim in record.evidence
    )
    description = escape(record.description or "No description in the Graph record.")
    if len(description) > 900:
        description = f"{description[:897]}…"
    public_url = record.public_urls[0] if record.public_urls else ""
    link = (
        f"<a class='record-link' href='{escape(public_url)}'>Open public record ↗</a>"
        if public_url
        else "<span class='muted'>No public URL in metadata</span>"
    )
    review_note = (
        "<p class='review-note'><strong>Human review:</strong> "
        f"{escape(record.review_note)}</p>"
        if record.review_note
        else ""
    )
    return f"""
    <article class="record">
      <div class="record-top">
        <div>{badge_html}</div>
        <span class="decision {escape(record.decision)}">{escape(record.decision)}</span>
      </div>
      <h2>{escape(record.title or "Untitled record")}</h2>
      <p>{description}</p>
      {review_note}
      <dl>
        <div><dt>OpenAIRE id</dt><dd><code>{escape(record.record_id)}</code></dd></div>
        <div><dt>PID</dt><dd>{escape(_primary_pid(record))}</dd></div>
        <div><dt>Provenance</dt><dd>{escape(", ".join(record.provenance_sources) or "Missing")}</dd></div>
        <div><dt>Missing required</dt><dd>{missing}</dd></div>
      </dl>
      {link}
      <details>
        <summary>Inspect {len(record.evidence)} field-level claims</summary>
        <div class="table-wrap"><table>
          <thead><tr><th>Field</th><th>JSON pointer</th><th>Source</th><th>SHA-256</th></tr></thead>
          <tbody>{provenance_rows}</tbody>
        </table></div>
      </details>
    </article>
    """.strip()


def render_html(pack: EvidencePack) -> str:
    ready = sum(record.ready_for_follow_up for record in pack.records)
    cards = "\n".join(_record_card(record) for record in pack.records)
    warnings = "".join(f"<li>{escape(item)}</li>" for item in pack.warnings)
    status_class = "released" if pack.status == "released" else "draft"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" href="data:,">
  <title>OpenAIRE Evidence Ledger</title>
  <style>
    :root {{ color-scheme: light; --ink:#17231d; --muted:#5f6d66; --paper:#f4f1e9;
      --card:#fffdf7; --line:#d8d3c7; --green:#185b45; --amber:#9a5b05; --red:#8b2f2f; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; background:var(--paper); color:var(--ink); font:16px/1.55 Inter,ui-sans-serif,system-ui,sans-serif; }}
    main {{ width:min(1080px,calc(100% - 32px)); margin:0 auto; padding:56px 0 80px; }}
    header {{ border-bottom:1px solid var(--line); padding-bottom:32px; margin-bottom:28px; }}
    .eyebrow {{ color:var(--green); font-weight:750; letter-spacing:.12em; text-transform:uppercase; font-size:.77rem; }}
    h1 {{ font:700 clamp(2.4rem,6vw,5.4rem)/.96 Georgia,serif; letter-spacing:-.045em; max-width:850px; margin:.25em 0; }}
    .question {{ font:400 clamp(1.15rem,2.5vw,1.55rem)/1.4 Georgia,serif; max-width:850px; }}
    .summary {{ display:grid; grid-template-columns:repeat(3,1fr); gap:1px; background:var(--line); border:1px solid var(--line); margin:28px 0; }}
    .summary div {{ background:var(--card); padding:18px; }} .summary strong {{ display:block; font-size:1.8rem; }}
    .status {{ display:inline-block; padding:.28rem .65rem; border-radius:999px; font-weight:750; text-transform:uppercase; font-size:.75rem; }}
    .status.draft {{ color:var(--amber); background:#fff0ce; }} .status.released {{ color:var(--green); background:#dff3e9; }}
    .guardrails {{ background:#ebe7dc; padding:18px 22px; border-left:4px solid var(--amber); margin:0 0 30px; }}
    .guardrails h2 {{ margin:0 0 6px; font-size:1rem; }} .guardrails ul {{ margin:.4rem 0 0; padding-left:1.2rem; }}
    .record {{ background:var(--card); border:1px solid var(--line); padding:clamp(20px,4vw,36px); margin:18px 0; box-shadow:0 12px 40px #2b33240a; }}
    .record-top {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; }}
    .badge {{ display:inline-block; border:1px solid var(--line); border-radius:999px; padding:.22rem .52rem; margin:0 .32rem .32rem 0; font-size:.73rem; }}
    .decision {{ font-size:.75rem; font-weight:750; text-transform:uppercase; }}
    .decision.pending {{ color:var(--amber); }} .decision.accepted {{ color:var(--green); }} .decision.rejected {{ color:var(--red); }}
    .record h2 {{ font:650 clamp(1.35rem,3vw,2rem)/1.2 Georgia,serif; margin:.6rem 0; }}
    .review-note {{ background:#ebe7dc; border-left:3px solid var(--green); padding:10px 12px; }}
    dl {{ display:grid; grid-template-columns:1fr 1fr; gap:1px; background:var(--line); margin:22px 0; }}
    dl div {{ background:#faf8f1; padding:12px; min-width:0; }} dt {{ color:var(--muted); font-size:.72rem; text-transform:uppercase; letter-spacing:.06em; }}
    dd {{ margin:.25rem 0 0; overflow-wrap:anywhere; }} code {{ font:12px/1.4 ui-monospace,SFMono-Regular,monospace; }}
    .record-link {{ color:var(--green); font-weight:700; }} .muted {{ color:var(--muted); }}
    details {{ margin-top:22px; }} summary {{ cursor:pointer; font-weight:700; }} .table-wrap {{ overflow-x:auto; margin-top:12px; }}
    table {{ border-collapse:collapse; width:100%; font-size:.82rem; }} th,td {{ text-align:left; border-bottom:1px solid var(--line); padding:9px; vertical-align:top; }}
    footer {{ color:var(--muted); border-top:1px solid var(--line); margin-top:40px; padding-top:24px; }}
    @media (max-width:700px) {{ .summary,dl {{ grid-template-columns:1fr; }} main {{ padding-top:28px; }} }}
  </style>
</head>
<body>
<main>
  <header>
    <div class="eyebrow">Claim-level provenance · OpenAIRE Graph v3</div>
    <h1>Evidence before narrative.</h1>
    <p class="question">{escape(pack.question.question)}</p>
    <span class="status {status_class}">{escape(pack.status)}</span>
  </header>
  <section class="summary" aria-label="Evidence pack summary">
    <div><strong>{len(pack.records)}</strong><span>records inspected</span></div>
    <div><strong>{ready}</strong><span>follow-up fields complete</span></div>
    <div><strong>{sum(len(item.evidence) for item in pack.records)}</strong><span>source-bound claims</span></div>
  </section>
  <aside class="guardrails"><h2>Read this pack correctly</h2><ul>{warnings}</ul></aside>
  {cards}
  <footer>
    <p>MCP verification: <strong>{escape(str(pack.mcp.get("status", "unknown")))}</strong>. {escape(str(pack.mcp.get("note", "")))}</p>
    <p>Metadata: <a href="https://graph.openaire.eu/">OpenAIRE Graph</a>, reused under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Changes made: query-filtered selection, selected-field normalization, HTML-to-text description cleanup, report formatting, provenance pointers and value hashes. This prototype verifies metadata provenance; it does not assess scientific quality or policy suitability.</p>
  </footer>
</main>
</body>
</html>
"""


def write_outputs(pack: EvidencePack, output_dir: str | Path) -> dict[str, str]:
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    payload = pack.to_dict()
    files = {
        "evidence-pack.json": json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        "evidence-pack.md": render_markdown(pack),
        "evidence-pack.html": render_html(pack),
    }
    content_hashes = {
        name: hashlib.sha256(content.encode("utf-8")).hexdigest() for name, content in files.items()
    }
    files["manifest.json"] = (
        json.dumps(
            {
                "schema_version": pack.schema_version,
                "generated_at": pack.generated_at,
                "generator": {"name": "openaire-evidence-ledger", "version": "0.1.0"},
                "status": pack.status,
                "question_id": pack.question.id,
                "api": pack.api,
                "mcp": pack.mcp,
                "record_ids": [record.record_id for record in pack.records],
                "claim_count": sum(len(record.evidence) for record in pack.records),
                "files": {
                    name: {"sha256": digest, "bytes": len(files[name].encode("utf-8"))}
                    for name, digest in content_hashes.items()
                },
                "warnings": pack.warnings,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    for name, content in files.items():
        (target / name).write_bytes(content.encode("utf-8"))
    return {name: str(target / name) for name in files}
