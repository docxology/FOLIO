"""Real bounded-child parsing through the same source APIs used by the CLI."""

import os
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from folio.contracts import FolioError
from folio.extraction_models import DEFAULT_INGEST_LIMITS, IngestLimits
from folio.pdf_reader import extract_pdf
from folio.source import ingest_structured, make_anchor, resolve_anchor, validate_source
from folio.storage import Store
from tests.pdf_fixtures import encrypted_pdf, pdf_bytes, pdf_stream_bytes, text_run


def test_pdf_pages_and_exact_quote_survive_ingest_and_replay(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "source.pdf"
    _ = source.write_bytes(pdf_bytes("FOLIO source evidence.", "An alternative remains open."))
    store = Store(tmp_path / "library")
    # When
    receipt = ingest_structured(source, store)
    # Then
    text = store.read_blob(receipt.document.text_sha256, area="texts").decode()
    start = text.index("An alternative remains open.")
    anchor_id, _ = make_anchor(store, receipt.document_id, start, start + 28)
    assert resolve_anchor(store, anchor_id) == "An alternative remains open."
    assert [region.locator for region in receipt.structure.regions] == ["pdf/page/1", "pdf/page/2"]
    assert validate_source(store, receipt.document_id).valid


def test_empty_pdf_page_is_explicitly_unavailable() -> None:
    # Given
    source = pdf_bytes("Visible source text.", "")
    # When
    result = extract_pdf(source, DEFAULT_INGEST_LIMITS)
    # Then
    assert result.regions[1].available is False
    assert result.regions[1].start is None
    assert result.regions[1].reason == "no_extractable_text"


@pytest.mark.parametrize("source", [b"not a PDF", pdf_bytes(""), encrypted_pdf()])
def test_unavailable_or_malformed_pdf_is_an_explicit_failure(source: bytes) -> None:
    # Given: malformed, empty-layer and encrypted inputs are distinct unavailable sources.
    # When / Then
    with pytest.raises(FolioError):
        _ = extract_pdf(source, DEFAULT_INGEST_LIMITS)


def test_page_budget_rejects_before_publishing_document(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "pages.pdf"
    _ = source.write_bytes(pdf_bytes("first", "second"))
    store = Store(tmp_path / "library")
    # When / Then
    with pytest.raises(FolioError):
        _ = ingest_structured(source, store, limits=IngestLimits(max_pages=1))
    assert tuple(store.iter_record_bytes()) == ()


def test_pdf_decoding_budget_fails_without_partial_success() -> None:
    # Given
    source = pdf_bytes("A deliberately long content stream for a tiny decoding budget.")
    # When / Then
    with pytest.raises(FolioError):
        _ = extract_pdf(source, IngestLimits(max_decoded_stream_bytes=4))


def test_pdf_text_budget_fails_without_truncation() -> None:
    # Given
    source = pdf_bytes("A complete source sentence.")
    # When / Then
    with pytest.raises(FolioError):
        _ = extract_pdf(source, IngestLimits(max_text_bytes=4))


def test_json_escaping_does_not_reduce_the_accepted_text_budget() -> None:
    # Given: JSON transports double backslashes while the source budget counts UTF-8 bytes.
    text = "\\" * 20_000
    # When
    result = extract_pdf(pdf_bytes(text), IngestLimits(max_text_bytes=21_000))
    # Then
    assert result.text.rstrip("\n") == text


@pytest.mark.parametrize("deny_group_signal", [False, True])
def test_worker_timeout_reaps_the_real_owned_process(
    monkeypatch: pytest.MonkeyPatch,
    deny_group_signal: bool,
) -> None:
    # Given: wrap the actual spawn only to observe the kernel-owned PID.
    original = os.posix_spawn
    pids: list[int] = []

    def tracked_spawn(
        path: str,
        argv: list[str],
        env: Mapping[str, str],
        *,
        file_actions: Sequence[tuple[int, int, str, int, int]],
        setpgroup: int,
    ) -> int:
        pid = original(path, argv, env, file_actions=file_actions, setpgroup=setpgroup)
        pids.append(pid)
        return pid

    monkeypatch.setattr(os, "posix_spawn", tracked_spawn)
    if deny_group_signal:

        def refuse_group_signal(_pid: int, _sig: int) -> None:
            raise PermissionError

        monkeypatch.setattr(os, "killpg", refuse_group_signal)
    # When
    with pytest.raises(FolioError):
        _ = extract_pdf(pdf_bytes("Deadline fixture"), IngestLimits(wall_seconds=0.000001))
    # Then: the process is gone and has already been reaped, not just signalled.
    assert len(pids) == 1
    with pytest.raises(ProcessLookupError):
        os.kill(pids[0], 0)
    with pytest.raises(ChildProcessError):
        _ = os.waitpid(pids[0], os.WNOHANG)


def test_text_layer_order_can_put_a_qualification_before_the_claim_it_limits(
    tmp_path: Path,
) -> None:
    # Given a page whose stream draws a lower footnote before the sentence printed above it
    claim, qualification = "Recovery improved after treatment.", "Observed only in adults."
    source = tmp_path / "reordered.pdf"
    _ = source.write_bytes(
        pdf_stream_bytes(text_run(qualification, y=120) + b" " + text_run(claim, y=720))
    )
    store = Store(tmp_path / "library")
    # When
    receipt = ingest_structured(source, store)
    text = store.read_blob(receipt.document.text_sha256, area="texts").decode()
    # Then the extracted order follows the stream, the reverse of the order a reader sees
    assert text.index(qualification) < text.index(claim)
    # And each anchor still replays exactly, with a page locator and no page position
    for quote in (claim, qualification):
        anchor_id, _ = make_anchor(
            store, receipt.document_id, text.index(quote), text.index(quote) + len(quote)
        )
        assert resolve_anchor(store, anchor_id) == quote
    assert [region.locator for region in receipt.structure.regions] == ["pdf/page/1"]
