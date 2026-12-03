# ruff: noqa: INP001
"""Generate the article and reproduction chapter from their sources and the fact ledger.

Every quantity in either source is a ``{{fact.id}}`` token with a value in
``docs/manuscript-facts.json``. ``--check`` fails when the committed manuscript differs from
a fresh generation, when a token has no ledger entry, when a ledger entry is unused, or when
the source prose still carries a typed number.

A typed number is allowed only where it names something instead of measuring it: inside code,
link targets, citation labels and headings, and in the designations listed in ``DESIGNATIONS``
(a standard's number, a section, a date, a labelled stage or version).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
SOURCE = DOCS / "manuscript.src.md"
OUTPUT = DOCS / "manuscript.md"
REPRODUCTION_SOURCE = DOCS / "reproducibility.src.md"
REPRODUCTION_OUTPUT = DOCS / "reproducibility.md"
LEDGER = DOCS / "manuscript-facts.json"
SCHEMA = "folio.manuscript-facts.v2"
KINDS = frozenset({"computed", "asserted", "recorded"})
REFERENCES = "## References and artifacts"
TOKEN = re.compile(r"\{\{([a-z0-9_.]+)\}\}")
NUMBER = re.compile(r"(?<![A-Za-z0-9_])(?<![A-Za-z]-)\d+(?:[.,]\d+)*")
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DESIGNATIONS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bRFC \d+",
        r"\bWCAG \d+\.\d+",
        r"\bsections? \d+(?:\.\d+)*(?:\u2013\d+(?:\.\d+)*)?",
        r"\bAnnex #\d+",
        r"\brevision \d+",
        r"\bplate \d+, lines \d+\u2013\d+",
        r"\bstage \d+",
        r"\bversion \d+(?:\.\d+)*",
        r"\b\d+\.\d+\.\d+ (?:Keyboard|Animation)",
        rf"\b\d{{1,2}} (?:{MONTHS}) \d{{4}}",
        r"\(\d{4}\)",
        r"\b\d+% CI",
        r"\b\dD\b",
    )
)
MASKS = (
    re.compile(r"`[^`\n]*`"),
    re.compile(r"https?://[^\s]+"),
    re.compile(r"\[[^\]\n]*?, \d{4}[a-z]?(?:, [^\]\n]*)?\]"),
    re.compile(r"\]\([^)\n]*\)"),
)


class HydrationError(Exception):
    """One named disagreement between the source, the ledger and the generated manuscript."""


def load_ledger(path: Path = LEDGER) -> dict[str, dict[str, str]]:
    """Read the ledger and require a value, a kind and a source for every fact."""
    ledger = json.loads(path.read_text(encoding="utf-8"))
    if ledger.get("schema") != SCHEMA:
        message = f"the ledger schema must be {SCHEMA}"
        raise HydrationError(message)
    facts = ledger["facts"]
    for identity, fact in facts.items():
        if set(fact) != {"value", "kind", "source"} or fact["kind"] not in KINDS:
            message = f"fact {identity} needs a value, a kind in {sorted(KINDS)} and a source"
            raise HydrationError(message)
        if not fact["value"] or not fact["source"].strip():
            message = f"fact {identity} has an empty value or source"
            raise HydrationError(message)
    return facts


def hydrate(source: str, facts: dict[str, dict[str, str]]) -> str:
    """Replace every token with its ledger value; an unknown token is an error."""

    def value(match: re.Match[str]) -> str:
        identity = match.group(1)
        if identity not in facts:
            message = f"token {{{{{identity}}}}} has no ledger entry"
            raise HydrationError(message)
        return facts[identity]["value"]

    return TOKEN.sub(value, source)


def typed_numbers(source: str) -> list[str]:
    """List typed numbers in the scanned prose that no designation rule explains."""
    found: list[str] = []
    fenced = False
    prose = source.split(REFERENCES, maxsplit=1)[0]
    for number, line in enumerate(prose.splitlines(), start=1):
        if line.startswith("```"):
            fenced = not fenced
            continue
        if fenced or line.startswith("#"):
            continue
        masked = TOKEN.sub("", line)
        for mask in (*MASKS, *DESIGNATIONS):
            masked = mask.sub(lambda match: "~" * len(match.group()), masked)
        for match in NUMBER.finditer(masked):
            context = masked[max(0, match.start() - 30) : match.end() + 20]
            found.append(f"line {number}: {match.group()} in …{context}…")
    return found


def check(sources: dict[Path, Path], facts: dict[str, dict[str, str]]) -> list[str]:
    """Check each generated text and require the combined edition to use every fact."""
    problems: list[str] = []
    used: set[str] = set()
    for source_path, output_path in sources.items():
        source = source_path.read_text(encoding="utf-8")
        problems.extend(f"{source_path.name} {issue}" for issue in typed_numbers(source))
        used.update(TOKEN.findall(source))
        if hydrate(source, facts) != output_path.read_text(encoding="utf-8"):
            problems.append(f"{output_path.name} differs from a fresh generation; run this script")
    problems.extend(f"unused ledger fact: {identity}" for identity in sorted(set(facts) - used))
    return problems


def main() -> None:
    """Write the manuscript, or with ``--check`` report every problem and exit 1."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="Verify without writing")
    parser.add_argument("--source", type=Path, default=SOURCE, help="Token source")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Generated manuscript")
    parser.add_argument("--ledger", type=Path, default=LEDGER, help="Fact ledger")
    args = parser.parse_args()
    sources = {args.source: args.output}
    if args.source == SOURCE and args.output == OUTPUT:
        sources[REPRODUCTION_SOURCE] = REPRODUCTION_OUTPUT
    try:
        facts = load_ledger(args.ledger)
        if args.check:
            problems = check(sources, facts)
            if problems:
                sys.stderr.write("\n".join(problems) + "\n")
                raise SystemExit(1)
            return
        for source_path, output_path in sources.items():
            output_path.write_text(
                hydrate(source_path.read_text(encoding="utf-8"), facts), encoding="utf-8"
            )
    except HydrationError as error:
        sys.stderr.write(f"hydration failed: {error}\n")
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
