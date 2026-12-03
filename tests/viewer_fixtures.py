"""Real offline inquiry fixtures and a structural HTML inspection boundary."""

from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import override

from folio.assessment import Assessment, Observation, Run
from folio.contracts import Hash
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.records import put_record
from folio.source import ingest, make_anchor
from folio.storage import Store
from tests.domain_fixtures import frame


class ExportHTML(HTMLParser):
    """Accumulate parsed export structure to test actual embedding boundaries."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self.styles: list[str] = []
        self.elements: list[tuple[str, dict[str, str | None]]] = []
        self.active_script: bool = False
        self.active_style: bool = False
        self.feed(html)

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.append((tag, dict(attrs)))
        if tag == "script":
            self.active_script = True
            self.scripts.append("")
        if tag == "style":
            self.active_style = True
            self.styles.append("")

    @override
    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.active_script = False
        if tag == "style":
            self.active_style = False

    @override
    def handle_data(self, data: str) -> None:
        if self.active_script:
            self.scripts[-1] += data
        if self.active_style:
            self.styles[-1] += data


def viewer_fixture(path: Path, text: str = "first second") -> tuple[Store, Hash]:
    store = Store(path / "workspace")
    source = path / "source.txt"
    _ = source.write_text(text, encoding="utf-8", newline="")
    document_id, _ = ingest(source, store)
    anchor_id, _ = make_anchor(store, document_id, 0, len(text))
    item = frame("reading", ("a", "b"))
    frame_id = put_record(item, store)
    inquiry_id, _ = create_inquiry(
        store,
        InquirySpec(
            key="viewer",
            version=1,
            name="Offline reading",
            question="What is expressed?",
            definition="One exact source in a declared frame",
            scope=item.scope,
            document_ids=(document_id,),
            anchor_ids=(anchor_id,),
            frame_ids=(frame_id,),
            rationale="inspect source and interpretation separately",
        ),
    )
    return store, inquiry_id


def add_viewer_assessment(store: Store, inquiry: InquirySpec) -> Hash:
    run = Run(
        created_at=datetime(2026, 11, 6, tzinfo=UTC),
        assessor="researcher",
        adapter="manual",
        adapter_version="1",
        provider="local",
        input_ids=(*inquiry.anchor_ids, *inquiry.frame_ids),
    )
    run_id = put_record(run, store)
    return put_record(
        Assessment(
            anchor_id=inquiry.anchor_ids[0],
            frame_id=inquiry.frame_ids[0],
            rubric_version="1",
            run_id=run_id,
            applicability="applicable",
            rationale="Attributable reading",
            observations=(Observation(position_key="a", state="observed", stance="mixed"),),
        ),
        store,
    )
