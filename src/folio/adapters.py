"""Offline assessment boundaries; no network adapters or silent fallback."""

from dataclasses import dataclass
from typing import Protocol

from folio.assessment import Assessment, Observation
from folio.contracts import Hash, record_id
from folio.ontology import Frame


class AssessmentAdapter(Protocol):
    """An explicit adapter consumes an immutable anchor/frame/run selection."""

    def assess(self, anchor_id: Hash, frame: Frame, run_id: Hash) -> Assessment:
        """Return an attributable assessment without changing the inputs."""
        ...


@dataclass(frozen=True, slots=True)
class AbstainingAdapter:
    """A deterministic offline adapter that makes no interpretation claims."""

    name: str = "folio.abstaining"
    version: str = "1"

    def assess(self, anchor_id: Hash, frame: Frame, run_id: Hash) -> Assessment:
        """Explicitly abstain for every position in the supplied frame."""
        return Assessment(
            anchor_id=anchor_id,
            frame_id=record_id(frame),
            rubric_version=frame.rubric_version,
            run_id=run_id,
            observations=tuple(
                Observation(position_key=position.key, state="abstained")
                for position in frame.positions
            ),
            rationale="Offline adapter abstained; no interpretation was performed.",
        )


def import_assessment(data: bytes) -> Assessment:
    """Parse imported JSON as a strict closed assessment without executing its text."""
    return Assessment.model_validate_json(data)
