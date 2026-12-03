"""Reproducible synthetic examples; these are not scientific evidence."""

from typing import Final

from folio.composition import Configuration, Constraint, Option, Selection
from folio.contracts import record_id
from folio.ontology import Frame, Position, Scope

TRIAL_TEXT: Final = (
    "In this small trial the treatment improved the prespecified outcome. "
    "The estimate is imprecise, and baseline imbalance may explain part of the difference.\n"
)


def trial_frame() -> Frame:
    """Define overlapping causal possibilities in one synthetic passage."""
    return Frame(
        key="trial-explanations",
        version=1,
        question="Which explanations are engaged by this synthetic trial passage?",
        definition="Causal possibilities may contribute together; omission is not refutation.",
        scope=Scope(
            domain="synthetic trial",
            scale="one passage",
            time="unspecified",
            population="illustrative participants",
            purpose="annotation demonstration",
            boundaries=("No real trial or efficacy claim",),
        ),
        applicability="Reported trial outcomes and their causal explanations.",
        rubric_version="1",
        mode="overlapping",
        positions=(
            Position(
                key="effect",
                label="Treatment effect",
                kind="hypothesis",
                definition="The treatment contributed to the reported outcome.",
                scope="This synthetic trial; no general efficacy inference",
            ),
            Position(
                key="baseline",
                label="Baseline imbalance",
                kind="hypothesis",
                definition="Baseline differences contributed to the reported outcome.",
                scope="This synthetic trial; may coexist with treatment effect",
            ),
            Position(
                key="recovery",
                label="Natural recovery",
                kind="hypothesis",
                definition="Natural recovery contributed to the reported outcome.",
                scope="An alternative to investigate; not asserted by the passage",
            ),
        ),
    )


def conflicting_configuration(frame: Frame) -> Configuration:
    """Expose a higher-order editorial constraint without rejecting alternatives."""
    digest = record_id(frame)
    options = tuple(
        Option(frame_id=digest, position_key=position.key) for position in frame.positions
    )
    return Configuration(
        name="deliberate-higher-order-conflict",
        selections=(
            Selection(
                frame_id=digest, position_keys=tuple(position.key for position in frame.positions)
            ),
        ),
        constraints=(
            Constraint(
                kind="forbid_all",
                members=options,
                rationale="This illustrative investigation can fund at most two tracks.",
            ),
        ),
        rationale="All pairs are allowed, but the full three-track set exceeds an explicit budget.",
    )
