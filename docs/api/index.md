# FOLIO API quick reference

Install `folio-inquiry`; import `folio`. For other entry points, see the
[API overview](README.md), [Python module map](python.md), and
[full CLI and HTTP reference](../api.md).

## Records and workspaces

| Import | Input and result |
| --- | --- |
| `from folio import Record, record_id, FolioError` | `Record` is the frozen, strict base model. `record_id(record)` returns the lowercase SHA-256 ID of its canonical JSON, including schema and provenance fields. Computing the ID does not store the record or verify references. |
| `from folio.records import parse_record, put_record, put_records` | `parse_record(data: bytes)` takes JSON with a supported `kind`, rejects unknown fields and returns the concrete model without opening a workspace. `put_record(record, store)` validates the required reference and source closure before publishing and returns its ID. `put_records(records, store)` publishes dependencies first and returns IDs in input order; an I/O failure can leave a dependency-complete prefix, not a rollback. |
| `from folio.storage import Store` | `Store(path)` takes a `pathlib.Path` and creates missing storage areas. `Store(path, create=False)` requires an existing workspace and does not create or repair it. |
| `from folio.records import load_records, load_verified_records, verify_workspace` | `load_records(store)` returns records by ID after checking stored bytes and canonical record JSON. `load_verified_records(store)` also checks their required references and sources. `verify_workspace(store)` returns a tuple of diagnostic strings, empty on success. |

The `folio` executable and `python -m folio` expose the same commands. For the
commands below, `--workspace DIR` defaults to `.folio/library` when applicable.
`validate` needs no workspace; `objects`, `show`, `verify`, and `action` require
an existing one. Model responses are JSON on stdout.

| Command | Input and JSON result |
| --- | --- |
| `folio validate PATH` | Supported record JSON file; returns the parsed record. This checks schema, not workspace references. |
| `folio put PATH`, `folio register PATH`, `folio assess PATH` | Import any supported record, a frame, or an assessment, respectively. Check required references and return an `id` receipt. |
| `folio objects`, `folio show ID` | List retained `id`/`kind` pairs in `objects`, or return one retained record by its exact ID. |
| `folio verify` | Return `valid` and `errors`; exit 1 if verification reports errors, with the receipt still on stdout. |
| `folio action propose --spec PATH` | Read `ActionSpec` JSON; return `action_id` and `action`. |
| `folio action review ACTION_ID --spec PATH` | Read `ActionReviewSpec` JSON for that exact action; return `review_id` and `review`. |
| `folio action record-outcome ACTION_ID --spec PATH` | Read `ActionOutcomeSpec` JSON; return `outcome_id` and `outcome`, including `review_status_at_recording` computed from the exact consulted review IDs. |
| `folio action inspect ACTION_ID` | Return an `ActionInspection` without modifying the workspace. |

Use [action specifications and examples](../actions.md) for request fields.
In `folio.actions`, `propose_action(store, spec)`,
`review_action(store, action_id, spec)`, and
`record_action_outcome(store, action_id, spec)` take the corresponding model
from `folio.action_models` and return `(id, model)`. Invalid model input raises
Pydantic `ValidationError`; Python services use `FolioError` for domain and
integrity failures and can propagate I/O errors. At the CLI boundary, domain,
validation, I/O, and Unicode errors
produce `{"error": "…"}` on stderr and exit 1. Command usage errors are
handled separately by the CLI parser.

## Inspect an action

`from folio.actions import inspect_action`: call `inspect_action(store, action_id)`
with an existing `Store` and a full 64-character lowercase hex action ID.
The result embeds the proposal plus its reviews and outcomes, each paired with
its ID and listed in ID order. A malformed ID, a missing ID or an ID of the
wrong record kind is an error. Inspection also fails if invalid or unreadable
record metadata prevent loading the workspace record set or if a read limit is
exceeded.

- **Status** counts only reviews whose required reference and source closure
  is `verified`: none gives `unreviewed`, a unanimous decision gives
  `accepted` or `rejected`, and disagreement gives `conflicting`. Match
  `history_eligibility` entries by ID, not by index. Ineligible reviews and
  outcomes remain visible with `unavailable` or `mismatch` diagnostics.
  Outcomes do not vote, and inspection does not recompute an outcome's
  `review_status_at_recording` from current reviews.
- **Freshness** (`input_freshness`, `freshness_reasons`) is a separate
  revision check over the action and its semantic inputs. It is `current`,
  `stale`, or `ambiguous`. A superseded input can still have a verified closure,
  and a current input need not be verified.
- **Embedded identity**: parse saved results with
  `folio.action_inspection_models.ActionInspection.model_validate_json(...)`,
  not `parse_record`. Validation checks the embedded action against `action_id`.
  Each embedded review or outcome must pair one-to-one with a unique ID that
  matches its record identity, refer to the same action, and have exactly one
  eligibility entry keyed by its ID. No entries may refer to unretained history.
  Verified reviews and outcomes require a verified action and cannot predate it.
  A verified outcome requires its exact consulted reviews to be retained and
  verified, and cannot predate any of them. Its `review_status_at_recording`
  must match only the consulted decisions at recording, not later reviews.
  Verified outcome observations must use the exact frame-qualified positions
  proposed by the action. An original verified outcome starts at version 1.
  A verified revision must identify a verified predecessor with the same action
  and key, use the next version, and not predate that predecessor.
  Ineligible history remains visible with diagnostics. Violations, including an
  inspection status inconsistent with eligible reviews, raise `ValidationError`.
  For a verified action, version 1 has no predecessor and every later
  version names one. Inquiry, frame and predecessor IDs cannot stand in
  for one another. Verified outcomes cannot cite a known action, inquiry,
  frame, predecessor, review or outcome ID as evidence.

A saved inspection can be internally consistent even if an external record
is missing, a newer review exists or a source has changed. To check the current
workspace, call `folio.action_inspection.inspect_action(store, action_id)`
or run `folio action inspect ACTION_ID --workspace DIR` again.

From the repository root with the package available in your Python environment,
round-trip a synthetic inspection entirely in memory. Its retained decision is
`accepted`, but the unavailable review closure leaves the inspection `unreviewed`.

```sh
python -B - <<'PY'
from datetime import UTC, datetime

from folio import record_id
from folio.action_inspection_models import ActionHistoryEligibility, ActionInspection
from folio.action_models import ActionAlternative, InquiryAction, InquiryActionReview
from folio.composition import Option
from folio.report_eligibility import RecordEligibility

stamp = datetime(2026, 1, 1, tzinfo=UTC)
action = InquiryAction(
    key="seed-observation", version=1, inquiry_id="a" * 64,
    alternatives=tuple(
        ActionAlternative(
            position=Option(frame_id="b" * 64, position_key=key),
            predicted_outcome=prediction, implication="Distinguish the conditions.",
        )
        for key, prediction in (("warm", "More seedlings."), ("cool", "Fewer seedlings."))
    ),
    proposed_observation="Count seedlings in each group.",
    falsification_conditions=("The counts do not differ.",),
    rationale="Compare the predicted counts.", author="A. Example", authored_at=stamp,
)
action_id = record_id(action)
review = InquiryActionReview(
    action_id=action_id, decision="accepted", reviewer="R. Example",
    rationale="The counts distinguish the predictions.", reviewed_at=stamp,
)
review_id = record_id(review)
inspection = ActionInspection(
    action_id=action_id, action=action, status="unreviewed",
    review_ids=(review_id,), reviews=(review,), outcome_ids=(), outcomes=(),
    input_freshness="current", source_eligibility=RecordEligibility(state="verified"),
    history_eligibility=(ActionHistoryEligibility(
        id=review_id, eligibility=RecordEligibility(state="unavailable"),
    ),),
)
loaded = ActionInspection.model_validate_json(inspection.model_dump_json())
print(loaded.reviews[0].decision, loaded.status, loaded.input_freshness)
# accepted unreviewed current
PY
```
