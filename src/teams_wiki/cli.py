"""Command line for the fixed wiki compile pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from teams_wiki.config import load_config
from teams_wiki.errors import WikiError
from teams_wiki.pipeline import compile_wiki


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wiki-compile",
        description=(
            "Compile a team wiki. The stages are fixed; the config chooses "
            "source directories, extraction, and the graph."
        ),
    )
    parser.add_argument("--config", required=True, help="Path to a .toml or .json wiki config")
    parser.add_argument(
        "--root",
        default=".",
        help="Workspace root that source paths are relative to (default: .)",
    )
    parser.add_argument("--out", required=True, help="Path to write the compile JSON")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        result = compile_wiki(config, args.root)
    except WikiError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print(
        f"compiled {len(result.documents)} documents, "
        f"{len(result.graph['nodes'])} nodes, "
        f"{len(result.graph['edges'])} edges -> {out}"
    )
    return 0
