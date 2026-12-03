"""P3IF intake preserves exact public data and its private derived closure."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from folio import bounded_records
from folio._vendor.interchange_analysis import analyze_interchange, compare_interchange
from folio._vendor.interchange_audit import audit_interchange
from folio._vendor.p3if_interchange import canonical_bytes, load_interchange
from folio.cli import app
from folio.composition import compose
from folio.contracts import FolioError, record_id
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.ontology import Frame
from folio.p3if_library import (
    P3IFComparisonScopeError,
    analyze_p3if,
    audit_p3if,
    compare_p3if,
    export_p3if,
    import_p3if,
    inspect_p3if,
    list_p3if,
    relationship_configuration,
    transition_p3if,
)
from folio.p3if_models import P3IFImport, P3IFTransition
from folio.p3if_projection import MAX_P3IF_BYTES, project_p3if
from folio.records import put_record, verify_workspace
from folio.source import make_anchor
from folio.source_objects import ObjectReadBudgetError, ObjectReadLimits
from folio.storage import Store


def interchange_bytes() -> bytes:
    """Produce a small interoperable graph with one declared pair and one triad."""
    return json.dumps(
        {
            "format": "p3if.interchange",
            "version": 1,
            "framework": {"id": "test", "name": "Exact framework"},
            "properties": [
                {
                    "id": "p",
                    "name": "Traceability",
                    "domain": "test",
                    "description": "Keep origins.",
                }
            ],
            "processes": [
                {"id": "s", "name": "Check", "domain": "test", "description": "Inspect records."}
            ],
            "perspectives": [
                {
                    "id": "v",
                    "name": "Reviewer",
                    "domain": "test",
                    "description": "Checks provenance.",
                    "viewpoint": "Research steward",
                }
            ],
            "relationships": [
                {"id": "pair", "property_id": "p", "process_id": "s", "strength": 0},
                {"id": "triad", "property_id": "p", "process_id": "s", "perspective_id": "v"},
            ],
        },
        indent=2,
    ).encode()


def test_import_replays_and_projects_without_claiming_scores_or_constraints(tmp_path: Path) -> None:
    store = Store(tmp_path / "library")
    data = interchange_bytes()
    preview = project_p3if(data).summary
    assert tuple(store.iter_record_bytes()) == ()
    entry = import_p3if(store, data)
    assert entry.semantic_sha256 == preview.semantic_sha256
    assert store.read_blob(entry.source_sha256, area="sources") == data
    assert import_p3if(store, data) == entry
    assert list_p3if(store).entries == (entry,)
    assert {item.axis for item in entry.frames} == {"property", "process", "perspective"}
    frames = {item.frame_id: store.get_record(item.frame_id, Frame) for item in entry.frames}
    assert all(frame.mode == "overlapping" and not frame.relations for frame in frames.values())
    perspective = inspect_p3if(store, entry.import_id, axis="perspective").items[0]
    assert perspective["viewpoint"] == "Research steward"
    pair, triad = inspect_p3if(store, entry.import_id, axis="relationship").items
    assert pair["strength"] == 0
    assert "confidence" not in pair
    assert "strength" not in triad
    assert triad["perspective_id"] == "v"
    assert inspect_p3if(store, entry.import_id, query="traceability").total == 1
    configuration = relationship_configuration(store, entry.import_id, "pair")
    assert len(configuration.selections) == 2
    assert not configuration.constraints
    assert compose(configuration, frames).valid
    assert not verify_workspace(store)


def test_projection_identity_distinguishes_source_bytes_and_supports_inquiry(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "library")
    first = import_p3if(store, interchange_bytes())
    second = import_p3if(store, b" \n" + interchange_bytes())
    assert first.import_id != second.import_id
    assert first.document_id != second.document_id
    assert first.semantic_sha256 == second.semantic_sha256
    assert first.frames == second.frames
    exact = interchange_bytes().decode().index("Traceability")
    anchor_id, anchor = make_anchor(store, first.document_id, exact, exact + len("Traceability"))
    assert anchor.exact == "Traceability"
    frames = tuple(item.frame_id for item in first.frames)
    scope = store.get_record(frames[0], Frame).scope
    inquiry_id, _ = create_inquiry(
        store,
        InquirySpec(
            key="p3if-inquiry",
            name="Check exact imports",
            question="Which positions are applicable?",
            definition="Assess a bounded public framework",
            version=1,
            scope=scope,
            document_ids=(first.document_id,),
            anchor_ids=(anchor_id,),
            frame_ids=frames,
            rationale="Use all three dimensions and one exact source passage.",
        ),
    )
    inspected = inspect_inquiry(store, inquiry_id)
    assert len(inspected.cells) == 3
    assert all(cell.status == "no_assessment" for cell in inspected.cells)
    assert first.import_id in {item.id for item in inspected.records}
    assert not verify_workspace(store)


def test_invalid_graph_and_forged_projection_cannot_publish(tmp_path: Path) -> None:
    store = Store(tmp_path / "library")
    malformed = interchange_bytes().replace(b'"process_id": "s"', b'"process_id": "p"')
    with pytest.raises(FolioError, match="Invalid P3IF"):
        _ = import_p3if(store, malformed)
    assert all(
        not tuple((store.workspace / area).iterdir()) for area in ("records", "sources", "texts")
    )
    entry = import_p3if(store, interchange_bytes())
    persisted = store.get_record(entry.import_id, P3IFImport)
    forged = persisted.model_copy(update={"name": "Fabricated"})
    with pytest.raises(FolioError, match="does not match"):
        _ = put_record(forged, store)
    assert record_id(forged) not in {identity for identity, _ in store.iter_record_bytes()}


def test_canonical_encoding_can_exceed_the_wire_budget(tmp_path: Path) -> None:
    graph = load_interchange(interchange_bytes())
    data = canonical_bytes(graph)[:-1]
    with_metadata = data.replace(b'"framework":{', b'"framework":{"metadata":{"note":""},', 1)
    raw = with_metadata.replace(
        b'"note":""', b'"note":"' + b"a" * (MAX_P3IF_BYTES - len(with_metadata)) + b'"'
    )
    path = tmp_path / "graph.json"
    _ = path.write_bytes(raw)
    assert len(raw) == MAX_P3IF_BYTES
    assert load_interchange(raw).framework.id == graph.framework.id
    result = CliRunner().invoke(app, ["p3if", "preview", str(path)])
    assert result.exit_code == 1
    assert isinstance(result.exception, FolioError)
    assert "P3IF canonical encoding failed" in str(result.exception)


def test_p3if_import_cannot_exceed_the_bounded_record_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path)
    original = interchange_bytes()
    entry = import_p3if(store, original)
    retained = tuple(store.iter_record_bytes())
    budget = sum(len(data) for _, data in retained)
    monkeypatch.setattr(
        bounded_records,
        "RECORD_READ_LIMITS",
        ObjectReadLimits(object_bytes=budget, total_bytes=budget),
    )
    with pytest.raises(ObjectReadBudgetError, match="aggregate read byte limit"):
        _ = import_p3if(store, original.replace(b"Traceability", b"Different position wording"))
    assert tuple(store.iter_record_bytes()) == retained
    for area in ("sources", "texts"):
        assert tuple(path.name for path in (tmp_path / area).iterdir()) == (entry.source_sha256,)
    assert import_p3if(store, original) == entry
    assert list_p3if(store).entries == (entry,)


def test_retained_methods_match_public_engine_and_export_exact_bytes(tmp_path: Path) -> None:
    store = Store(tmp_path / "library")
    data = interchange_bytes()
    changed = data.replace(b'"perspective_id": "v"', b'"perspective_id": null')
    before = import_p3if(store, data)
    after = import_p3if(store, changed)
    original = load_interchange(data)
    revised = load_interchange(changed)
    record_bytes = tuple(store.iter_record_bytes())

    analysis = analyze_p3if(store, before.import_id)
    assert analysis.analysis == analyze_interchange(original)
    assert analysis.analysis.strength.zero == 1
    assert analysis.analysis.strength.omitted == 1
    comparison = compare_p3if(store, before.import_id, after.import_id)
    assert comparison.comparison == compare_interchange(original, revised)
    (change,) = comparison.comparison.groups[-1].modified
    assert change.fields == ("perspective_id",)
    assert change.rewired
    audit = audit_p3if(store, before.import_id, after.import_id)
    assert audit.audit == audit_interchange(data, changed)
    assert audit.audit.classification == "declared_change"
    assert audit.audit.changes[-1].rewired == 1
    assert export_p3if(store, before.import_id) == data
    assert export_p3if(store, before.import_id, canonical=True) == canonical_bytes(original)
    assert tuple(store.iter_record_bytes()) == record_bytes


def test_comparison_and_catalog_bind_framework_ids_and_detect_bad_source(tmp_path: Path) -> None:
    store = Store(tmp_path / "library")
    original = import_p3if(store, interchange_bytes())
    foreign = import_p3if(store, interchange_bytes().replace(b'"id": "test"', b'"id": "foreign"'))
    assert list_p3if(store, framework_id="test").entries == (original,)
    assert list_p3if(store, framework_id="Test").total == 0
    with pytest.raises(P3IFComparisonScopeError):
        _ = compare_p3if(store, original.import_id, foreign.import_id)
    (store.workspace / "sources" / original.source_sha256).unlink()
    with pytest.raises(FolioError):
        _ = analyze_p3if(store, original.import_id)


def test_catalog_accepts_any_wire_valid_exact_framework_id(tmp_path: Path) -> None:
    store = Store(tmp_path)
    raw = interchange_bytes().replace(b'"id": "test"', b'"id": "\\u001c"')
    original = import_p3if(store, raw)
    assert original.framework_id == "\x1c"
    result = CliRunner().invoke(
        app, ["p3if", "list", "--workspace", str(tmp_path), "--framework-id", original.framework_id]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["entries"][0]["import_id"] == original.import_id


def test_transition_windows_preserve_axis_positions_and_event_order(tmp_path: Path) -> None:
    store = Store(tmp_path / "library")
    original = load_interchange(interchange_bytes()).model_dump(mode="json", exclude_unset=True)
    original["relationships"] = []
    earlier = import_p3if(store, json.dumps(original).encode())
    original["relationships"] = [
        {"id": f"relationship-{index:03d}", "property_id": "p", "process_id": "s"}
        for index in range(257)
    ]
    later = import_p3if(store, json.dumps(original).encode())

    first = transition_p3if(store, earlier.import_id, later.import_id, offset=0)
    assert first.offset == 0
    assert first.total == 257
    assert first.next_offset == 256
    assert len(first.transition.events) == 256
    second = transition_p3if(store, earlier.import_id, later.import_id, offset=first.next_offset)
    assert second.offset == 256
    assert second.total == first.total
    assert second.next_offset is None
    assert second.transition.axes == first.transition.axes
    (last,) = second.transition.events
    assert last.id == "relationship-256"
    assert last.before is None
    assert last.after == ("p", "s", None)
    full = transition_p3if(store, earlier.import_id, later.import_id)
    assert full.transition.events == (*first.transition.events, last)
    arguments = [
        "p3if",
        "transition",
        earlier.import_id,
        later.import_id,
        "--workspace",
        str(store.workspace),
    ]
    result = CliRunner().invoke(app, [*arguments, "--offset", str(first.next_offset)])
    assert result.exit_code == 0, result.output
    assert P3IFTransition.model_validate_json(result.stdout) == second
