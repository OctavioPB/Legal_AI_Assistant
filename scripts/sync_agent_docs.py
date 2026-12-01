"""Copy the tracked engineering docs into a coding agent's local `.claude/` folder.

`docs/engineering/` is the source of truth and is versioned. `.claude/` is local and ignored by git:
the agent reads its rules, skills and commands from there, so this script keeps that copy identical
to the docs.
Edit the files under docs/engineering/, then run:

    python scripts/sync_agent_docs.py           # write the local copies
    python scripts/sync_agent_docs.py --check   # exit 1 if a local copy differs (nothing written)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "engineering"
AGENT = ROOT / ".claude"

RULES = ("architecture", "jurisdictions", "multi-tenancy", "prompts", "rag", "style")
SKILLS = ("decision-record", "eval-runner", "legal-chunking", "prompt-lab")
COMMANDS = ("new-jurisdiction", "run-golden")


def pairs() -> list[tuple[Path, Path]]:
    out = [(DOCS / "DEVELOPMENT.md", AGENT / "CLAUDE.md")]
    out += [(DOCS / f"{n}.md", AGENT / "rules" / f"{n}.md") for n in RULES]
    out += [(DOCS / "procedures" / f"{n}.md", AGENT / "skills" / n / "SKILL.md") for n in SKILLS]
    out += [(DOCS / "procedures" / f"{n}.md", AGENT / "commands" / f"{n}.md") for n in COMMANDS]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sync_agent_docs")
    ap.add_argument("--check", action="store_true", help="report differences, write nothing")
    a = ap.parse_args(argv)
    stale = []
    for src, dst in pairs():
        text = src.read_bytes()
        if dst.exists() and dst.read_bytes() == text:
            continue
        stale.append(dst.relative_to(ROOT).as_posix())
        if not a.check:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(text)
    verb = "differ" if a.check else "updated"
    print(f"{len(stale)} local file(s) {verb}" + (": " + ", ".join(stale) if stale else ""))
    return 1 if a.check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
