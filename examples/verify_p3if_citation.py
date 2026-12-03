# ruff: noqa: INP001
"""Check one P3IF citation side against a frozen answer key, using only the standard library.

The check is independent of FOLIO. It reads the original snapshot bytes and the external
case manifest, and it optionally compares a proof emitted by ``folio p3if source-citation``.
Every failure is an explicit error, so the checks still run under ``python -O``.

A present side must agree with the key on the source digest, JSON Pointer, both half-open
intervals and the quotation digest. Both byte offsets are recomputed from the decoded
prefixes, and the pointer's array element is located by position, so a repeated value
elsewhere in the file cannot satisfy the check. An absent side requires the validated
collection to contain no declaration with the requested stable ID.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from typing import Any

COLLECTIONS = {
    "framework": "framework",
    "property": "properties",
    "process": "processes",
    "perspective": "perspectives",
    "relationship": "relationships",
}
SIDES = ("before", "after")
_WHITESPACE = " \t\r\n"
_ARRAY_INDEX = re.compile(r"0|[1-9][0-9]*")


class CitationCheckError(Exception):
    """One named disagreement between the source, the key and a supplied proof."""


def _require(condition: object, message: str) -> None:
    if not condition:
        raise CitationCheckError(message)


def _unique_members(pairs: list[tuple[str, object]]) -> dict[str, object]:
    members = dict(pairs)
    _require(len(members) == len(pairs), "JSON object has a duplicate member")
    return members


_DECODER = json.JSONDecoder(object_pairs_hook=_unique_members)


def _read_object(path: Path) -> dict[str, Any]:
    document = _DECODER.decode(path.read_text(encoding="utf-8"))
    _require(isinstance(document, dict), "manifest or proof must contain a JSON object")
    return document


def pointer_tokens(pointer: str) -> list[str]:
    """Split an RFC 6901 pointer and unescape ``~1`` before ``~0``."""
    _require(pointer.startswith("/"), f"pointer must start with '/': {pointer!r}")
    return [token.replace("~1", "/").replace("~0", "~") for token in pointer[1:].split("/")]


def _skip(text: str, index: int) -> int:
    while index < len(text) and text[index] in _WHITESPACE:
        index += 1
    return index


def _member_start(text: str, member: str) -> int:
    """Locate the beginning of one top-level JSON value."""
    index = _skip(text, 0)
    _require(text[index : index + 1] == "{", "the snapshot must be a JSON object")
    index = _skip(text, index + 1)
    while text[index : index + 1] != "}":
        key, index = _DECODER.raw_decode(text, index)
        index = _skip(text, index)
        _require(text[index : index + 1] == ":", "malformed JSON object")
        index = _skip(text, index + 1)
        if key == member:
            return index
        _, index = _DECODER.raw_decode(text, index)
        index = _skip(text, index)
        if text[index : index + 1] == ",":
            index = _skip(text, index + 1)
    message = f"the snapshot has no top-level {member!r} member"
    raise CitationCheckError(message)


def _array_intervals(text: str, index: int) -> list[tuple[int, int]]:
    _require(text[index : index + 1] == "[", "the declaration collection must be an array")
    intervals: list[tuple[int, int]] = []
    index = _skip(text, index + 1)
    while text[index : index + 1] != "]":
        _, end = _DECODER.raw_decode(text, index)
        intervals.append((index, end))
        index = _skip(text, end)
        if text[index : index + 1] == ",":
            index = _skip(text, index + 1)
    return intervals


def element_intervals(text: str, collection: str) -> list[tuple[int, int]]:
    """Return the half-open codepoint interval of each element of one top-level array."""
    return _array_intervals(text, _member_start(text, collection))


def _key_row(manifest: dict[str, Any], case_id: str, kind: str, stable_id: str) -> dict[str, Any]:
    cases = [case for case in manifest["cases"] if case["case_id"] == case_id]
    _require(len(cases) == 1, f"the manifest must hold exactly one case {case_id}")
    rows = [row for row in cases[0]["citations"] if (row["kind"], row["id"]) == (kind, stable_id)]
    _require(len(rows) == 1, f"the key must hold exactly one {kind} row for {stable_id}")
    return {"case": cases[0], "row": rows[0]}


def _pointer_interval(text: str, kind: str, pointer: str) -> tuple[int, int]:
    member = COLLECTIONS[kind]
    tokens = pointer_tokens(pointer)
    if kind == "framework":
        _require(tokens == [member], "the pointer must address /framework")
        start = _member_start(text, member)
        _, end = _DECODER.raw_decode(text, start)
        return start, end
    _require(
        len(tokens) == 2 and tokens[0] == member and _ARRAY_INDEX.fullmatch(tokens[1]),  # noqa: PLR2004
        f"the pointer must address one element of /{member}",
    )
    intervals = element_intervals(text, member)
    position = int(tokens[1])
    _require(position < len(intervals), "the pointer index lies outside the collection")
    return intervals[position]


def _check_present(
    original: bytes, kind: str, stable_id: str, expected: dict[str, Any]
) -> dict[str, Any]:
    text = original.decode("utf-8")
    start, end = expected["start_char"], expected["end_char"]
    _require(type(start) is int and type(end) is int, "the codepoint offsets must be integers")
    _require(0 <= start < end <= len(text), "the codepoint interval lies outside the source")
    start_byte = len(text[:start].encode("utf-8"))
    end_byte = len(text[:end].encode("utf-8"))
    _require(
        type(expected["start_byte"]) is int
        and type(expected["end_byte"]) is int
        and (start_byte, end_byte) == (expected["start_byte"], expected["end_byte"]),
        "the byte interval differs from the one computed from the decoded prefixes",
    )
    quotation = original[start_byte:end_byte]
    _require(
        sha256(quotation).hexdigest() == expected["quote_sha256"],
        "the quotation digest differs from the key",
    )
    _require(
        _pointer_interval(text, kind, expected["pointer"]) == (start, end),
        "the interval is a different occurrence from the element the pointer addresses",
    )
    declaration = json.loads(quotation)
    _require(declaration.get("id") == stable_id, "the quoted declaration has a different ID")
    return {"pointer": expected["pointer"], "start": start, "end": end}


def _check_absent(snapshot: dict[str, Any], kind: str, stable_id: str) -> dict[str, Any]:
    collection = snapshot.get(COLLECTIONS[kind])
    if kind == "framework":
        _require(isinstance(collection, dict), "the snapshot has no framework object")
        collection = [collection]
    else:
        _require(isinstance(collection, list), f"the snapshot has no {COLLECTIONS[kind]} array")
    _require(
        all(item.get("id") != stable_id for item in collection),
        "the key records an absence, yet the collection declares this ID",
    )
    return {"checked_declarations": len(collection)}


def _check_proof(proof: dict[str, Any], expected: dict[str, Any] | None, facts: dict) -> None:
    _require(proof.get("source_sha256") == facts["source_sha256"], "proof names another source")
    _require(
        (proof.get("kind"), proof.get("declaration_id")) == (facts["kind"], facts["id"]),
        "proof names another declaration",
    )
    _require("span" in proof, "proof is missing its span field")
    span = proof["span"]
    if expected is None:
        _require(span is None, "proof reports a span where the key records an absence")
        return
    _require(span is not None, "proof reports an absence where the key records a span")
    _require(isinstance(span, dict), "proof span must contain a JSON object")
    _require(
        all(type(span[field]) is int for field in ("start", "end", "start_byte", "end_byte")),
        "proof span offsets must be integers",
    )
    reported = (
        span["pointer"],
        span["start"],
        span["end"],
        span["start_byte"],
        span["end_byte"],
        span["quote_sha256"],
    )
    wanted = (
        expected["pointer"],
        expected["start_char"],
        expected["end_char"],
        expected["start_byte"],
        expected["end_byte"],
        expected["quote_sha256"],
    )
    _require(reported == wanted, "proof span differs from the frozen key")


def verify(  # noqa: PLR0913
    manifest: dict[str, Any],
    original: bytes,
    *,
    case_id: str,
    kind: str,
    stable_id: str,
    side: str,
    proof: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a receipt for one verified side, or raise ``CitationCheckError``."""
    _require(kind in COLLECTIONS, f"unknown declaration kind: {kind}")
    _require(side in SIDES, f"side must be one of {SIDES}")
    key = _key_row(manifest, case_id, kind, stable_id)
    digest = sha256(original).hexdigest()
    _require(
        digest == key["case"][f"{side}_sha256"],
        "the source bytes differ from the frozen snapshot for this side",
    )
    snapshot = _DECODER.decode(original.decode("utf-8"))
    _require(isinstance(snapshot, dict), "the snapshot must be a JSON object")
    expected = key["row"][side]
    facts = {
        "case_id": case_id,
        "side": side,
        "kind": kind,
        "id": stable_id,
        "source_sha256": digest,
    }
    if expected is None:
        outcome = {"result": "verified_absence", **_check_absent(snapshot, kind, stable_id)}
    else:
        _require(expected["source_sha256"] == digest, "the key row names another source")
        outcome = {"result": "verified", **_check_present(original, kind, stable_id, expected)}
    if proof is not None:
        _check_proof(proof, expected, facts)
    return {**facts, **outcome, "proof_compared": proof is not None}


def main() -> None:
    """Verify one side and print its receipt, or exit 1 with the named disagreement."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, required=True, help="Frozen case manifest")
    parser.add_argument("--source", type=Path, required=True, help="Original snapshot for --side")
    parser.add_argument("--case", required=True, help="Case ID, for example A04")
    parser.add_argument("--kind", required=True, choices=sorted(COLLECTIONS))
    parser.add_argument("--id", required=True, help="Stable declaration ID")
    parser.add_argument("--side", required=True, choices=SIDES)
    parser.add_argument("--proof", type=Path, help="Optional `folio p3if source-citation` output")
    args = parser.parse_args()
    try:
        receipt = verify(
            _read_object(args.manifest),
            args.source.read_bytes(),
            case_id=args.case,
            kind=args.kind,
            stable_id=args.id,
            side=args.side,
            proof=_read_object(args.proof) if args.proof else None,
        )
    except CitationCheckError as error:
        sys.stderr.write(f"citation check failed: {error}\n")
        raise SystemExit(1) from error
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
        sys.stderr.write("citation check failed: the source, manifest or proof could not be read\n")
        raise SystemExit(1) from error
    sys.stdout.write(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
