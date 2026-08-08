from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .models import QuestionSpec
from .pack import build_pack, snapshot_live
from .render import write_outputs
from .review import update_decision_file
from .validate import validate_pack


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _command_snapshot(args: argparse.Namespace) -> int:
    spec = QuestionSpec.from_toml(args.question)
    fixture = snapshot_live(spec)
    target = Path(args.output)
    _write_json(target, fixture)
    print(f"Wrote {len(fixture['records'])} hydrated records to {target}")
    return 0


def _command_build(args: argparse.Namespace) -> int:
    spec = QuestionSpec.from_toml(args.question)
    fixture_path = Path(args.fixture)
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    pack = build_pack(
        spec,
        fixture,
        decisions_path=args.decisions,
        mcp_trace_path=args.mcp_trace,
    )
    files = write_outputs(pack, args.output_dir)
    print(f"Built {pack.status} pack with {len(pack.records)} records:")
    for path in files.values():
        print(f"  {path}")
    return 0


def _command_decide(args: argparse.Namespace) -> int:
    update_decision_file(
        args.decisions,
        record_id=args.record_id,
        decision=args.decision,
        note=args.note,
    )
    print(f"Recorded {args.decision} for {args.record_id}")
    return 0


def _command_validate(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.pack).read_text(encoding="utf-8"))
    errors = validate_pack(payload)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Valid evidence pack: {args.pack}")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="openaire-ledger",
        description="Build a human-reviewed, claim-level evidence pack from the OpenAIRE Graph.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    snapshot = commands.add_parser("snapshot", help="Fetch and hydrate a live Graph API fixture")
    snapshot.add_argument("--question", default="examples/question.toml")
    snapshot.add_argument("--output", default="examples/fixtures/openaire-live.json")
    snapshot.set_defaults(func=_command_snapshot)

    build = commands.add_parser("build", help="Build JSON, Markdown and HTML evidence packs")
    build.add_argument("--question", default="examples/question.toml")
    build.add_argument("--fixture", default="examples/fixtures/openaire-live.json")
    build.add_argument("--decisions", default="examples/decisions.json")
    build.add_argument("--mcp-trace")
    build.add_argument("--output-dir", default="examples/output")
    build.set_defaults(func=_command_build)

    decide = commands.add_parser("decide", help="Record a human accept/reject decision")
    decide.add_argument("--decisions", default="examples/decisions.json")
    decide.add_argument("--record-id", required=True)
    decide.add_argument("--decision", choices=["pending", "accepted", "rejected"], required=True)
    decide.add_argument("--note", default="")
    decide.set_defaults(func=_command_decide)

    validate = commands.add_parser("validate", help="Validate an evidence-pack JSON file")
    validate.add_argument("pack", nargs="?", default="examples/output/evidence-pack.json")
    validate.set_defaults(func=_command_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
