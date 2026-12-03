# Record inquiry actions and reviewed outcomes

FOLIO records manually authored proposals, independent review decisions and observed outcomes. Each has its own immutable ID. The commands retain an inquiry's reasoning and evidence history; they do not execute the proposed work, call a model or certify an observation.

Start from a saved inquiry whose exact document, anchor and frame IDs are known. Use `folio objects --workspace DIR`, `folio show ID --workspace DIR` and `folio inquiry inspect INQUIRY_ID --workspace DIR` to inspect those inputs. The templates below use placeholders: replace every capitalized ID with a returned 64-character content hash. The `effect` and `baseline` keys are positions in the synthetic trial frame; use keys from your selected frame.

The runnable trial action example uses the exact IDs from the synthetic inquiry and its retained review. It records a textual reading of the trial passage. [Run the complete action example](../examples/README.md#record-and-review-a-trial-action)

## Propose an observation

Save an ActionSpec as `action.json`:

```json
{
  "key": "trial-source-check",
  "version": 1,
  "inquiry_id": "INQUIRY_ID",
  "alternatives": [
    {
      "position": {"frame_id": "FRAME_ID", "position_key": "effect"},
      "predicted_outcome": "The retained passage reports an outcome associated with treatment.",
      "implication": "That report would be relevant to the treatment-effect interpretation."
    },
    {
      "position": {"frame_id": "FRAME_ID", "position_key": "baseline"},
      "predicted_outcome": "The retained passage describes baseline differences that could affect the comparison.",
      "implication": "Those differences would remain an alternative explanation to examine."
    }
  ],
  "context_ids": ["ANCHOR_ID"],
  "proposed_observation": "Read the exact retained passage and record which of these descriptions it supports.",
  "falsification_conditions": [
    "The cited passage does not contain the information required by a predicted description."
  ],
  "assumptions": ["The selected quotation preserves the context needed for this reading."],
  "limitations": ["This synthetic example supports no clinical or general efficacy inference."],
  "rationale": "Make the proposed reading and its alternatives explicit before recording a result.",
  "author": "Named researcher",
  "authored_at": "2026-11-06T12:00:00Z"
}
```

```sh
folio action propose --spec action.json --workspace .folio/demo
folio action inspect ACTION_ID --workspace .folio/demo
```

The proposal requires 2–32 distinct frame-qualified alternatives. Each frame must belong to the exact selected inquiry, and each position key must exist in that frame. Alternatives may overlap; naming them does not declare exhaustiveness or exclusivity. Context IDs must name saved records. Publication validates their complete required reference closure and source quotations.

For a revision, retain the same action `key`, set `revision_of` to its exact predecessor and increment `version` by one. The selected inquiry must remain on the same inquiry lineage, and authorship cannot predate the predecessor. Old proposals and decisions remain retained. A new action key begins at version 1.

## Retain an independent review

Save an ActionReviewSpec as `action-review.json`:

```json
{
  "decision": "accepted",
  "reviewer": "Named reviewer",
  "rationale": "The proposed source check is explicit enough to review in this selected inquiry.",
  "reviewed_at": "2026-11-06T13:00:00Z"
}
```

```sh
folio action review ACTION_ID --spec action-review.json --workspace .folio/demo
```

`decision` is `accepted` or `rejected`. The timestamp must be timezone-aware and cannot predate the proposal. Every review is a separate retained record, including repeated decisions and disagreement; separate storage does not prove reviewers are statistically or institutionally independent.

Inspection aggregates verified decisions for that exact action as `unreviewed`, `accepted`, `rejected` or `conflicting`. A verified accepted and a verified rejected review produce `conflicting`, regardless of their order. Unverified decisions remain visible with their eligibility and reasons and cannot change current status. There is no automatic execution, majority rule or last-review-wins replacement.

## Record an observed outcome

Perform any authorized reading or observation outside FOLIO, then save the relevant Claim/Evidence records through the ordinary semantic import workflow. An Evidence record identifies its claim and may identify a document and anchor; preserve its access, verification and limitations accurately. An outcome requires at least one saved Evidence ID, which does not by itself establish that evidence's truth or independence.

Save an ActionOutcomeSpec as `outcome.json`:

```json
{
  "key": "trial-source-check-result",
  "version": 1,
  "summary": "A reader recorded what the selected synthetic passage says.",
  "observations": [
    {
      "position": {"frame_id": "FRAME_ID", "position_key": "effect"},
      "observation": "The cited passage reports the stated outcome.",
      "implication": "This observation concerns the report's wording and does not establish a causal effect."
    }
  ],
  "evidence_ids": ["EVIDENCE_ID"],
  "review_ids": ["REVIEW_ID"],
  "limitations": ["The result is a manually recorded reading of a synthetic source."],
  "author": "Named researcher",
  "recorded_at": "2026-11-06T14:00:00Z"
}
```

```sh
folio action record-outcome ACTION_ID --spec outcome.json --workspace .folio/demo
folio action inspect ACTION_ID --workspace .folio/demo
folio verify --workspace .folio/demo
```

Outcome observations select exact alternatives from the action. Consulted reviews must belong to that exact action and cannot postdate the outcome; the outcome cannot predate its action. The service computes `review_status_at_recording` from exactly the supplied `review_ids`. Leave `review_ids` empty to record an `unreviewed` snapshot. Conflicting or rejected consulted decisions remain labeled and do not prevent a manually recorded outcome. An outcome is not evidence that an action was approved or executed by FOLIO.

Later reviews can change the action's current aggregate review status while the outcome's consulted-review snapshot remains unchanged. Outcome revisions use the same outcome key, exact action ID and next version, with `revision_of` naming the predecessor. They cannot redirect an existing outcome history to a different action.

## Audit a retained decision

Record and later inspect three different observations. The current action status aggregates eligible reviews of the exact action. The outcome retains the status calculated from the consulted review IDs at recording time. The current evidence eligibility reports whether the retained input closure and quotations can be verified now. Review a disputed outcome with its recorded context and consult `folio verify` for workspace-wide integrity.

## Read the history and agenda

```sh
folio action inspect ACTION_ID --workspace .folio/demo
folio inquiry agenda INQUIRY_ID --workspace .folio/demo
folio provenance trace ACTION_ID --workspace .folio/demo --depth 16 --nodes 1000 --edges 4096
folio render INQUIRY_ID --workspace .folio/demo --output action-review.html
```

Action inspection returns the exact proposal, all retained reviews and outcomes, input freshness and the action's observed source-closure eligibility. Read current review status separately from each outcome's historical snapshot. The inquiry agenda includes unreviewed/conflicting action decisions and retained outcome history alongside source and coverage work; it offers no scientific ranking.

The offline viewer's paginated ledger exposes action alternatives, predictions, assumptions, falsification conditions, reviews, outcomes, evidence and labeled provenance links. A retained outcome with unverified evidence or consulted reviews keeps its original status-at-recording as history, with the failed eligibility shown separately. The ledger also retains frame-operation and reanchor histories without promoting their proposals. Pagination changes presentation only. The entire bounded export remains plaintext, including the source and reviewer metadata; see [privacy](privacy.md). A provenance trace keeps blob/fingerprint terminals unchecked and does not replace `verify`.
