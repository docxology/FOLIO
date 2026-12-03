"""A deterministic worked inquiry through the production storage contracts."""

from datetime import UTC, datetime
from typing import Literal, assert_never

from folio.assessment import Assessment, Claim, Evidence, Observation, Policy, Review, Run, Target
from folio.contracts import record_id
from folio.demo_samples import TRIAL_TEXT, trial_frame
from folio.records import put_record
from folio.source import Document, ParserProvenance, make_anchor
from folio.storage import Store

type DemoLabel = Literal["outcome", "uncertainty", "baseline"]


def create_demo(store: Store) -> None:
    """Preserve separate outcome, uncertainty and causal claims with explicit absence."""
    data = TRIAL_TEXT.encode("utf-8")
    document = Document(
        source_sha256=store.put_blob(data, area="sources"),
        text_sha256=store.put_blob(data, area="texts"),
        parser=ParserProvenance(name="folio.utf8", version="1"),
    )
    document_id = put_record(document, store)
    frame = trial_frame()
    frame_id = put_record(frame, store)
    passages: tuple[tuple[DemoLabel, str, Literal["empirical", "causal"]], ...] = (
        (
            "outcome",
            "In this small trial the treatment improved the prespecified outcome.",
            "empirical",
        ),
        ("uncertainty", "The estimate is imprecise", "empirical"),
        ("baseline", "baseline imbalance may explain part of the difference.", "causal"),
    )
    for label, passage, claim_type in passages:
        start = TRIAL_TEXT.index(passage)
        anchor_id, _ = make_anchor(store, document_id, start, start + len(passage))
        claim = Claim(
            anchor_id=anchor_id,
            claim_type=claim_type,
            speaker="Synthetic trial narrator",
            attribution="author",
        )
        claim_id = put_record(claim, store)
        evidence = Evidence(
            claim_id=claim_id,
            document_id=document_id,
            anchor_id=anchor_id,
            locator=f"synthetic passage, codepoints {start}:{start + len(passage)}",
            relation="contextual",
            access="available",
            verification="verified",
            directness="Exact source quotation checked; no independent clinical data",
            scope_match="Only the attributed statement in this synthetic passage",
            limitations=("Synthetic demonstration; not evidence of treatment efficacy",),
            dependency_clusters=("same-synthetic-passage",),
        )
        evidence_id = put_record(evidence, store)
        observations: tuple[Observation, ...]
        match label:
            case "outcome":
                observations = (
                    Observation(
                        position_key="effect",
                        state="observed",
                        stance="endorses",
                        engagement="substantive",
                        evidence_ids=(evidence_id,),
                    ),
                    Observation(position_key="recovery", state="not_observed"),
                )
            case "uncertainty":
                observations = (Observation(position_key="recovery", state="not_observed"),)
            case "baseline":
                observations = (
                    Observation(
                        position_key="baseline",
                        state="observed",
                        stance="neutral",
                        engagement="substantive",
                        evidence_ids=(evidence_id,),
                        expressed_uncertainty="may explain part of the difference",
                    ),
                    Observation(position_key="recovery", state="not_observed"),
                )
            case _:
                assert_never(label)
        inputs = {anchor_id, claim_id, frame_id}
        inputs.update(identity for item in observations for identity in item.evidence_ids)
        run = Run(
            created_at=datetime(2026, 11, 6, tzinfo=UTC),
            assessor="FOLIO worked example",
            adapter="manual-example",
            adapter_version="1",
            input_ids=tuple(sorted(inputs)),
        )
        run_id = put_record(run, store)
        _ = put_record(
            Assessment(
                anchor_id=anchor_id,
                claim_id=claim_id,
                frame_id=frame_id,
                rubric_version="1",
                run_id=run_id,
                applicability="applicable",
                observations=observations,
                rationale="Illustrative manual annotation; absent in this span is not disproven.",
                review=Review(note="Demonstration annotation, not expert adjudication."),
            ),
            store,
        )
    _ = put_record(
        Policy(
            name="Investigate neglected alternatives",
            version=1,
            frame_id=record_id(frame),
            document_ids=(document_id,),
            metric="position_coverage",
            targets=(Target(position_key="recovery", value=0.5),),
            authority="Demonstration editor",
            rationale="An investigative intention; not a probability or equal-truth requirement.",
        ),
        store,
    )
