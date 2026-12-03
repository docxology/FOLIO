"""Storage integrity and preservation behavior."""

import errno
import hashlib
import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.contracts import FolioError, Record, canonical_bytes
from folio.storage import Store, remove_pending


class Example(Record):
    kind: str = "example"
    value: str


def test_blob_is_idempotent_and_keeps_existing_inode(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    digest = store.put_blob(b"exact\r\nbytes", area="sources")
    inode = (store.workspace / "sources" / digest).stat().st_ino
    # When
    repeated = store.put_blob(b"exact\r\nbytes", area="sources")
    # Then
    assert repeated == hashlib.sha256(b"exact\r\nbytes").hexdigest()
    assert (store.workspace / "sources" / repeated).stat().st_ino == inode
    assert store.read_blob(repeated, area="sources") == b"exact\r\nbytes"


def test_record_roundtrips_canonical_bytes(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path)
    record = Example(value="😀 café")
    digest = store.put_record(record)
    # When
    restored = store.get_record(digest, Example)
    # Then
    assert restored == record
    assert list(store.iter_record_bytes()) == [(digest, canonical_bytes(record))]


def test_publication_syncs_the_directory_after_removing_the_pending_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path)
    directory = tmp_path / "records"
    sync = os.fsync
    synced = False

    def checking_sync(descriptor: int) -> None:
        nonlocal synced
        if os.path.samestat(os.fstat(descriptor), directory.stat()):
            assert tuple(directory.glob(".pending-*")) == ()
            synced = True
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", checking_sync)
    identity = store.put_record(Example(value="published"))
    assert synced
    assert (directory / identity).is_file()


@pytest.mark.parametrize("digest", ["../outside", "a" * 63, "A" * 64, "f" * 65, ""])
def test_rejects_malformed_identifiers(tmp_path: Path, digest: str) -> None:
    # Given
    store = Store(tmp_path)
    # When / Then
    with pytest.raises(FolioError, match="identifier"):
        _ = store.read_blob(digest, area="sources")


def test_existing_corruption_is_preserved_and_refused(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path)
    digest = store.put_blob(b"original", area="sources")
    path = tmp_path / "sources" / digest
    _ = path.write_bytes(b"damaged")
    # When / Then
    with pytest.raises(FolioError, match="SHA-256"):
        _ = store.put_blob(b"original", area="sources")
    assert path.read_bytes() == b"damaged"


def test_read_detects_changed_bytes(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path)
    digest = store.put_blob(b"original", area="texts")
    _ = (tmp_path / "texts" / digest).write_bytes(b"changed")
    # When / Then
    with pytest.raises(FolioError, match="SHA-256"):
        _ = store.read_blob(digest, area="texts")


@pytest.mark.parametrize("area", ["sources", "texts", "records"])
def test_rejects_symlinked_storage_directory(tmp_path: Path, area: str) -> None:
    # Given
    workspace = tmp_path / "vault"
    workspace.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    (workspace / area).symlink_to(external, target_is_directory=True)
    # When / Then
    with pytest.raises(FolioError):
        _ = Store(workspace)
    assert list(external.iterdir()) == []


def test_rejects_symlinked_workspace_ancestor(tmp_path: Path) -> None:
    # Given
    external = tmp_path / "external"
    external.mkdir()
    link = tmp_path / "link"
    link.symlink_to(external, target_is_directory=True)
    # When / Then
    with pytest.raises(FolioError, match="pass its physical path"):
        _ = Store(link / "vault")
    assert list(external.iterdir()) == []


def test_rejects_symlinked_blob(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    external = tmp_path / "external"
    _ = external.write_bytes(b"outside")
    digest = hashlib.sha256(b"outside").hexdigest()
    (store.workspace / "sources" / digest).symlink_to(external)
    # When / Then
    with pytest.raises(FolioError):
        _ = store.read_blob(digest, area="sources")


def test_revalidates_directories_after_construction(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    (store.workspace / "records").rmdir()
    external = tmp_path / "external"
    external.mkdir()
    (store.workspace / "records").symlink_to(external, target_is_directory=True)
    # When / Then
    with pytest.raises(FolioError):
        _ = store.put_record(Example(value="blocked"))
    assert list(external.iterdir()) == []


def test_verify_collects_damage_from_independent_areas(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path)
    first = store.put_blob(b"first", area="sources")
    second = store.put_blob(b"second", area="texts")
    _ = (tmp_path / "sources" / first).write_bytes(b"changed")
    _ = (tmp_path / "texts" / second).write_bytes(b"changed")
    _ = (tmp_path / "records" / "bad-name").write_bytes(b"{}")
    # When
    failures = store.verify_files()
    # Then
    assert len(failures) == 3
    assert any(first in failure for failure in failures)
    assert any(second in failure for failure in failures)
    assert any("bad-name" in failure for failure in failures)


def test_record_rejects_valid_hash_of_noncanonical_json(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path)
    data = b'{"value":"hello", "schema_version":"0.1", "kind":"example"}'
    digest = hashlib.sha256(data).hexdigest()
    _ = (tmp_path / "records" / digest).write_bytes(data)
    # When / Then
    with pytest.raises(FolioError, match="canonical"):
        _ = store.get_record(digest, Example)


def test_record_rejects_wrong_schema(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path)
    digest = store.put_record(Record())
    # When / Then
    with pytest.raises(FolioError, match="Example"):
        _ = store.get_record(digest, Example)


def test_record_is_immutable() -> None:
    # Given
    record = Example(value="original")
    # When / Then
    with pytest.raises(ValidationError):
        record.value = "changed"


def test_failed_publication_leaves_no_pending_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "vault")
    link = os.link

    def failing_link(*_args: object, **_kwargs: object) -> None:
        message = "injected link failure"
        raise OSError(errno.EIO, message)

    monkeypatch.setattr(os, "link", failing_link)
    # When
    with pytest.raises(FolioError, match="injected link failure"):
        _ = store.put_blob(b"never published", area="sources")
    monkeypatch.setattr(os, "link", link)
    # Then
    assert sorted(path.name for path in (store.workspace / "sources").iterdir()) == []
    assert store.verify_files() == ()


def test_cleanup_failure_does_not_mask_the_original_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "vault")
    unlink = os.unlink

    def failing_fsync(_descriptor: int) -> None:
        raise OSError(errno.ENOSPC, "injected full disk")

    def failing_unlink(path: str, *, dir_fd: int | None = None) -> None:
        if path.startswith(".pending-"):
            raise OSError(errno.EACCES, "injected cleanup failure")
        unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "fsync", failing_fsync)
    monkeypatch.setattr(os, "unlink", failing_unlink)
    # When / Then
    with pytest.raises(FolioError, match="injected full disk") as failure:
        _ = store.put_blob(b"bytes", area="texts")
    cause = failure.value.__cause__
    assert isinstance(cause, OSError)
    assert cause.errno == errno.ENOSPC


def test_successful_publication_reports_cleanup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        _ = (tmp_path / ".pending-x").write_bytes(b"")
        unlink = os.unlink

        def failing_unlink(path: str, *, dir_fd: int | None = None) -> None:
            if path == ".pending-x":
                raise OSError(errno.EACCES, "injected cleanup failure")
            unlink(path, dir_fd=dir_fd)

        monkeypatch.setattr(os, "unlink", failing_unlink)
        # When / Then
        with (
            pytest.raises(OSError, match="injected cleanup failure"),
            remove_pending(directory, ".pending-x"),
        ):
            pass
    finally:
        os.close(directory)
