import argparse
import json
import sys
from pathlib import Path

from .pipeline import get_pipeline, retrieve_context, store_complaint


def main():
    parser = argparse.ArgumentParser(description="Local telecom complaint retrieval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ingest")
    for command in ("query", "store"):
        sub = commands.add_parser(command)
        sub.add_argument("input", help="Complaint JSON file or - for stdin")
        sub.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "ingest":
        output = get_pipeline().ingest_report
    else:
        try:
            data = json.loads(
                sys.stdin.read()
                if args.input == "-"
                else Path(args.input).read_text(encoding="utf-8-sig")
            )
        except (ValueError, OSError):
            data = None
        output = (retrieve_context if args.command == "query" else store_complaint)(
            data
        )
    serialized = json.dumps(output, ensure_ascii=False, indent=2)
    if getattr(args, "output", None):
        args.output.write_text(serialized + "\n", encoding="utf-8")
    else:
        # JSON escapes allow piping from Windows terminals with legacy code pages.
        print(json.dumps(output, ensure_ascii=True, indent=2))
    return int(output.get("status") in {"error", "invalid_input", "conflict"})


if __name__ == "__main__":
    sys.exit(main())
