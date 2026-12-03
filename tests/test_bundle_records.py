"""Manifest identity and source quotation replay are verified independently of ZIP order."""

import hashlib
from pathlib import Path

import pytest

from folio.bundle_archive import inspect_bundle
from folio.bundle_export import export_workspace
from folio.bundle_models import BundleEntry, BundleManifest, canonical_bundle_bytes
from folio.contracts import FolioError, canonical_bytes
from folio.records import load_records
from folio.source import Anchor
from tests.bundle_fixtures import (
    populated_workspace,
    workspace_objects,
    write_archive,
    write_object_bundle,
)


def test_rejects_valid_typed_record_in_noncanonical_json(tmp_path: Path) -> None:
    # Given
    record = canonical_bytes(
        Anchor(document_id="f" * 64, start=0, end=1, exact="x", prefix="", suffix="")
    ).replace(b":", b": ", 1)
    bundle = tmp_path / "noncanonical.zip"
    write_object_bundle(bundle, ((f"records/{hashlib.sha256(record).hexdigest()}", record),))
    # When / Then
    with pytest.raises(FolioError, match="Noncanonical"):
        _ = inspect_bundle(bundle)


def test_replays_source_quotation_context_before_accepting_bundle(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    anchors = [record for record in load_records(store).values() if isinstance(record, Anchor)]
    anchor = anchors[0]
    changed = canonical_bytes(
        Anchor(
            document_id=anchor.document_id,
            start=anchor.start,
            end=anchor.end,
            exact=anchor.exact,
            prefix="tampered context",
            suffix=anchor.suffix,
        )
    )
    old_name = f"records/{hashlib.sha256(canonical_bytes(anchor)).hexdigest()}"
    retained = tuple(item for item in workspace_objects(store.workspace) if item[0] != old_name)
    bundle = tmp_path / "quotation.zip"
    write_object_bundle(
        bundle, (*retained, (f"records/{hashlib.sha256(changed).hexdigest()}", changed))
    )
    # When / Then
    with pytest.raises(FolioError, match="quotation or context"):
        _ = inspect_bundle(bundle)


def test_rejects_manifest_payload_size_disagreement(tmp_path: Path) -> None:
    # Given
    data = b"source"
    digest = hashlib.sha256(data).hexdigest()
    entry = BundleEntry(name=f"sources/{digest}", sha256=digest, size=len(data) + 1)
    manifest = BundleManifest(entries=(entry,))
    bundle = tmp_path / "size.zip"
    write_archive(bundle, (("manifest.json", canonical_bundle_bytes(manifest)), (entry.name, data)))
    # When / Then
    with pytest.raises(FolioError, match="size or SHA-256"):
        _ = inspect_bundle(bundle)


def test_rejects_duplicate_manifest_entries(tmp_path: Path) -> None:
    # Given
    data = b"source"
    digest = hashlib.sha256(data).hexdigest()
    entry = BundleEntry(name=f"sources/{digest}", sha256=digest, size=len(data))
    raw_entry = canonical_bundle_bytes(entry).strip()
    manifest = b"".join(
        (
            b'{"entries":[',
            raw_entry,
            b",",
            raw_entry,
            b'],"format_version":"0.2","kind":"workspace_bundle",',
            b'"scope":"all_workspace_objects"}\n',
        )
    )
    bundle = tmp_path / "duplicate-manifest.zip"
    write_archive(bundle, (("manifest.json", manifest), (entry.name, data)))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_export_does_not_create_missing_source_workspace(tmp_path: Path) -> None:
    # Given
    missing = tmp_path / "missing"
    # When / Then
    with pytest.raises(FolioError):
        _ = export_workspace(missing, tmp_path / "bundle.zip")
    assert not missing.exists()
