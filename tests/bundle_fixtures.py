"""Small real object graphs and archive construction for bundle tests."""

import hashlib
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from folio.bundle_models import BundleEntry, BundleManifest, canonical_bundle_bytes
from folio.source import ingest, make_anchor
from folio.storage import Store


def populated_workspace(root: Path) -> Store:
    store = Store(root / "workspace")
    source = root / "source.md"
    _ = source.write_bytes("A😀 café\r\nquoted passage".encode())
    identity, _ = ingest(source, store)
    _ = make_anchor(store, identity, 1, 2)
    _ = store.put_blob(b"unreferenced original", area="sources")
    _ = store.put_blob(b"unreferenced text", area="texts")
    return store


def workspace_objects(root: Path) -> tuple[tuple[str, bytes], ...]:
    return tuple(
        (str(path.relative_to(root)), path.read_bytes())
        for path in sorted(root.glob("*/*"))
        if path.is_file()
    )


def archive_objects(path: Path) -> tuple[tuple[str, bytes], ...]:
    with ZipFile(path) as archive:
        return tuple((name, archive.read(name)) for name in archive.namelist())


def write_archive(path: Path, objects: tuple[tuple[str, bytes], ...]) -> None:
    with ZipFile(path, "w", compression=ZIP_STORED) as archive:
        for name, data in objects:
            archive.writestr(name, data)


def write_object_bundle(path: Path, objects: tuple[tuple[str, bytes], ...]) -> None:
    manifest = BundleManifest(
        entries=tuple(
            BundleEntry(name=name, sha256=hashlib.sha256(data).hexdigest(), size=len(data))
            for name, data in sorted(objects)
        )
    )
    write_archive(path, (("manifest.json", canonical_bundle_bytes(manifest)), *objects))
