"""The standalone citation verifier agrees with the frozen public key and refuses tampering."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import JsonValue, TypeAdapter

from folio.p3if_change_evidence import P3IFChangeKind, preview_p3if_source_citation
from folio.p3if_library import import_p3if
from folio.storage import Store

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "examples" / "verify_p3if_citation.py"
_FIXTURES = _ROOT / "tests" / "fixtures" / "p3if-public"
_MANIFEST = _FIXTURES / "case-manifest.json"
_REMOVED = "43bbdf6b-9e6e-49d1-b39b-8afdc108a5ec"
_ADDED = "p3if.navigation-study.scienceresearch/property~reporting-revision"
_REWIRED = "9facc6b7-ad5f-4138-968f-d3ccc87c74f7"
_A04: tuple[tuple[P3IFChangeKind, str, str, str], ...] = (
    ("property", _REMOVED, "before", "verified"),
    ("property", _REMOVED, "after", "verified_absence"),
    ("property", _ADDED, "before", "verified_absence"),
    ("property", _ADDED, "after", "verified"),
    ("relationship", _REWIRED, "before", "verified"),
    ("relationship", _REWIRED, "after", "verified"),
)
_OBJECT = TypeAdapter(dict[str, JsonValue])


def _check(
    manifest: Path, kind: str, stable_id: str, side: str, *extra: str, source: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-O",
            str(_SCRIPT),
            "--manifest",
            str(manifest),
            "--source",
            str(source if source is not None else _FIXTURES / "A04" / f"{side}.json"),
            "--case",
            "A04",
            "--kind",
            kind,
            "--id",
            stable_id,
            "--side",
            side,
            *extra,
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )


def _tampered(tmp_path: Path, side: str, field: str, value: JsonValue) -> Path:
    """Copy the manifest with one field of the rewired relationship's key row replaced."""
    manifest = _OBJECT.validate_json(_MANIFEST.read_bytes())
    cases = manifest["cases"]
    assert isinstance(cases, list)
    for case in cases:
        assert isinstance(case, dict)
        if case["case_id"] != "A04":
            continue
        rows = case["citations"]
        assert isinstance(rows, list)
        for row in rows:
            assert isinstance(row, dict)
            if row["id"] == _REWIRED:
                if field == "span":
                    row[side] = value
                else:
                    span = row[side]
                    assert isinstance(span, dict)
                    span[field] = value
    path = tmp_path / "manifest.json"
    _ = path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


@pytest.mark.parametrize(("kind", "stable_id", "side", "result"), _A04)
def test_every_a04_side_verifies_against_the_frozen_key_and_a_folio_proof(
    tmp_path: Path, kind: P3IFChangeKind, stable_id: str, side: str, result: str
) -> None:
    # Given a proof FOLIO computed from its own retained copy of the snapshot
    store = Store(tmp_path / "workspace")
    entry = import_p3if(store, (_FIXTURES / "A04" / f"{side}.json").read_bytes())
    proof = tmp_path / "proof.json"
    _ = proof.write_text(
        preview_p3if_source_citation(store, entry.import_id, kind, stable_id).model_dump_json(),
        encoding="utf-8",
    )
    # When the standard-library check compares the source, the external key and the proof
    completed = _check(_MANIFEST, kind, stable_id, side, "--proof", str(proof))
    # Then
    assert completed.returncode == 0, completed.stderr
    receipt = _OBJECT.validate_json(completed.stdout)
    assert (receipt["result"], receipt["proof_compared"]) == (result, True)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("pointer", "/relationships/41", "different occurrence"),
        ("pointer", "/relationships/042", "pointer must address"),
        ("pointer", "/relationships/\uff14\uff12", "pointer must address"),
        ("start_byte", 37296, "byte interval differs"),
        ("quote_sha256", "0" * 64, "quotation digest differs"),
        ("source_sha256", "0" * 64, "key row names another source"),
        ("span", None, "collection declares this ID"),
    ],
)
def test_a_tampered_key_row_fails_with_the_named_disagreement(
    tmp_path: Path, field: str, value: JsonValue, message: str
) -> None:
    # Given
    manifest = _tampered(tmp_path, "before", field, value)
    # When
    completed = _check(manifest, "relationship", _REWIRED, "before")
    # Then
    assert completed.returncode == 1
    assert message in completed.stderr


@pytest.mark.parametrize(
    ("tamper", "message"),
    [
        ("null", "proof must contain a JSON object"),
        ("duplicate", "JSON object has a duplicate member"),
        ("fractional", "proof span offsets must be integers"),
    ],
)
def test_proof_file_cannot_omit_or_ambiguously_encode_a_citation(
    tmp_path: Path, tamper: str, message: str
) -> None:
    store = Store(tmp_path / "workspace")
    entry = import_p3if(store, (_FIXTURES / "A04" / "before.json").read_bytes())
    citation = preview_p3if_source_citation(store, entry.import_id, "relationship", _REWIRED)
    proof_text = citation.model_dump_json()
    if tamper == "duplicate":
        proof_text = '{"span":null,' + proof_text[1:]
    elif tamper == "fractional":
        assert citation.span is not None
        proof_text = proof_text.replace(
            f'"start":{citation.span.start}', f'"start":{citation.span.start}.0', 1
        )
    else:
        proof_text = "null"
    proof = tmp_path / "proof.json"
    _ = proof.write_text(proof_text, encoding="utf-8")
    completed = _check(_MANIFEST, "relationship", _REWIRED, "before", "--proof", str(proof))
    assert completed.returncode == 1
    assert message in completed.stderr


def test_the_wrong_snapshot_role_is_refused_before_any_location_check() -> None:
    # Given the After key row and the Before bytes
    completed = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(_SCRIPT),
            "--manifest",
            str(_MANIFEST),
            "--source",
            str(_FIXTURES / "A04" / "before.json"),
            "--case",
            "A04",
            "--kind",
            "relationship",
            "--id",
            _REWIRED,
            "--side",
            "after",
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    # Then
    assert completed.returncode == 1
    assert "differ from the frozen snapshot" in completed.stderr


def test_framework_pointer_proof_is_checked_at_the_exact_top_level_value(tmp_path: Path) -> None:
    quote = '{"id":"archive","name":"Archive 🗂"}'
    prefix = '{"format":"p3if.interchange","version":1,"framework":'
    source = tmp_path / "framework.json"
    suffix = ',"properties":[],"processes":[],"perspectives":[],"relationships":[]}'
    raw = (prefix + quote + suffix).encode()
    _ = source.write_bytes(raw)
    source_digest = sha256(raw).hexdigest()
    span = {
        "source_sha256": source_digest,
        "pointer": "/framework",
        "start_char": len(prefix),
        "end_char": len(prefix + quote),
        "start_byte": len(prefix.encode()),
        "end_byte": len((prefix + quote).encode()),
        "quote_sha256": sha256(quote.encode()).hexdigest(),
    }
    manifest = tmp_path / "manifest.json"
    _ = manifest.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "A04",
                        "before_sha256": source_digest,
                        "citations": [{"kind": "framework", "id": "archive", "before": span}],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    store = Store(tmp_path / "workspace")
    entry = import_p3if(store, raw)
    proof = tmp_path / "proof.json"
    citation = preview_p3if_source_citation(store, entry.import_id, "framework", "archive")
    _ = proof.write_text(citation.model_dump_json(), encoding="utf-8")
    completed = _check(
        manifest, "framework", "archive", "before", "--proof", str(proof), source=source
    )
    assert completed.returncode == 0, completed.stderr
    receipt = _OBJECT.validate_json(completed.stdout)
    assert (receipt["pointer"], receipt["proof_compared"]) == ("/framework", True)
