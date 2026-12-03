# Run and verify a local inquiry

Start with `uv run folio demo --workspace .folio/demo` in a FOLIO checkout to retain a synthetic annotated trial passage. The examples below use `folio` directly. Prefix commands with `uv run` when using the checkout environment. Common receipts name the returned hash in `document_id`, `anchor_id`, `inquiry_id` or `action_id`. The imports `register`, `put` and `assess` return `id`. Use `folio objects --workspace .folio/demo` to find retained IDs and `folio show ID --workspace .folio/demo` for exact definitions. Replace the illustrative IDs below with the returned 64-character hashes. [Installed CLI](api.md#install-a-built-wheel)

## Name the selected inquiry

An inquiry specifies its question, scope and membership explicitly. The checkout's `examples/trial-inquiry.json` names the exact demo document and all three anchors. To define your own selection, save a JSON file matching this example and supply the retained IDs and an appropriate scope.

```json
{
  "key": "trial-review",
  "version": 1,
  "name": "Trial explanations",
  "question": "Which causal explanations deserve further investigation?",
  "definition": "A selected passage examined through fallible explanatory alternatives.",
  "scope": {
    "domain": "synthetic trial",
    "scale": "selected passages",
    "time": "unspecified",
    "population": "illustrative participants",
    "purpose": "demonstrate inquiry",
    "boundaries": ["No real clinical inference"]
  },
  "document_ids": ["DOCUMENT_ID"],
  "anchor_ids": ["ANCHOR_ID"],
  "frame_ids": ["FRAME_ID"],
  "rationale": "Make the selected evidence and alternative space inspectable."
}
```

```sh
folio inquiry create --spec inquiry.json --workspace .folio/demo
folio inquiry inspect INQUIRY_ID --workspace .folio/demo
folio inquiry agenda INQUIRY_ID --workspace .folio/demo
folio render INQUIRY_ID --workspace .folio/demo --output trial.html
```

An inquiry with empty `anchor_ids` still names documents and frames. Its extracted text lies outside the selected anchor set. Limits are 200 documents, 200 anchors, 30 frames and 10,000 anchor-position cells. Inspection admits record names, counts and sizes before it reads record bodies: 16 MiB per record and 64 MiB across the graph. It reads source and text blobs needed by its verification, with a 32 MiB per-object and 128 MiB aggregate replay budget. Inspection has additional explicit history, interval, text and serialized-output budgets. Exceeding a limit refuses the output and preserves the retained history. Use smaller workspaces for oversized record graphs and smaller inquiries for large selected source sets. Run `verify` for a full workspace audit.

The viewer separates raw observation state, applicability, citation eligibility and freshness. No assessment, explicitly not assessed, abstained, not applicable, not observed, ambiguous, historical-only, unavailable and mismatch remain distinct. Source access and unsupported extraction regions appear independently. Disjoint position judgments can coexist; disagreement affects the conflicting position without inventing observations for omitted positions. Gaps describe what this finite inquiry has not currently assessed; they do not establish what the whole document or world lacks.

The agenda organizes administrative follow-up. It lists source problems, unresolved judgments, selected intervals without current assessment, text outside selected passages, unreviewed or conflicting actions, and recorded outcome history. In the offline page, inspect gap and agenda intervals for exact Unicode excerpts, offsets and structural locators. Paginated action, frame-operation and reanchor histories expose all retained decisions and outcomes in the bounded snapshot. Pagination does not discard data. Regenerate the read-only export after workspace changes.

## Revise an assessment after review

Use the write-enabled dashboard to verify and select any additional evidence, retain an inquiry successor if membership expands, and revise the current **Changes requested** assessment. The new draft keeps the same target passage and frame. It has its own run and requires a new attributed review. Use the revision action to carry the former decision forward as immutable history. [Assessment authoring and re-review](live-authoring.md#add-evidence-and-respond-to-changes-requested)

## Record proposed work and its observed outcome

```sh
folio action propose --spec action.json --workspace .folio/demo
folio action review ACTION_ID --spec action-review.json --workspace .folio/demo
folio action record-outcome ACTION_ID --spec outcome.json --workspace .folio/demo
folio action inspect ACTION_ID --workspace .folio/demo
```

Use the [action JSON templates](actions.md) to supply qualified alternatives, predicted outcomes, falsification conditions and authorship. Each review is an independent retained decision. An outcome cites saved Evidence records and the exact review IDs consulted; its historical review status is computed from those IDs. FOLIO records manually authored proposals and observations. These commands do not execute experiments, generate model judgments or infer approval from an outcome.

## Follow exact provenance

Choose a check that matches the question you need answered.

| Question | Check |
| --- | --- |
| Which retained records declare or refer to this input? | `folio provenance trace RECORD_ID --workspace DIR` follows typed fields forward and selected reverse review, derivation, and revision links. |
| Does this saved quotation still resolve exactly? | `folio resolve ANCHOR_ID --workspace DIR` replays its document and verifies the quotation and context. |
| Can the recorded parser reproduce this document? | `folio source validate DOCUMENT_ID --workspace DIR` checks original bytes, extracted text, parser replay, and revision ancestry. |
| Does the retained workspace satisfy its integrity checks? | `folio verify --workspace DIR` checks canonical records, required references, and applicable source replay. |

A trace exposes missing records and unchecked blob or fingerprint terminals. Its `integrity_checked` flag remains `false`. Defaults cap the input at 10,000 records and 50,000 examined references, and traversal at depth 16, 1,000 record nodes, and 4,096 edges. Limits fail explicitly. The offline viewer also follows embedded links between exact retained records. [Provenance API](api.md#python-interfaces-and-integrity) · [Source replay](sources.md#replay-a-source-or-quotation)

## Prepare an inquiry from a P3IF change

Retain two P3IF snapshots with the same public framework ID. Compare them in the desired direction: the first selection becomes **Before (baseline)** and the second **After (comparison)**. Choose a stable declaration from the 3D view, a planar view, the **Table**, or the change list. Replay the exact source objects, retain the present-side anchors, and add them to a new inquiry draft. Review their selection and submit the inquiry explicitly. Once retained, audit the saved comparison reference and its exact citation chain. [P3IF comparison and audit](p3if.md#explore-a-transition-and-cite-a-change)

The public A04 case and the synthetic worked inquiry follow the same five steps: exact evidence, inquiry scope, assessment, reviewer decision, and retained result. Practice both before adapting the workflow to your own material. A04 starts from a P3IF change and ends with one approved assessment. The worked inquiry starts from a text note and passes through **Changes requested** before its revision is approved. [One teaching thread](manuscript.md#an-evidence-chain-shared-by-both-cases) · [Revise an assessment after review](#revise-an-assessment-after-review)

## Relocate a quotation by explicit review

```sh
folio source ingest revised.md --revision-of OLD_DOCUMENT --workspace .folio/demo
folio reanchor propose OLD_ANCHOR --target NEW_DOCUMENT --workspace .folio/demo
```

The proposal retains exact case-sensitive candidates with bounded context and structural locators. Zero candidates means no exact match in that target; multiple candidates are ambiguous. A truncated search cannot establish uniqueness. The original anchor is never moved. Inspect the returned candidate offsets and save a review spec:

```json
{
  "decision": "accepted",
  "selected_candidate": 0,
  "reviewer": "Named reviewer",
  "rationale": "This candidate preserves the intended source context.",
  "reviewed_at": "2026-11-06T12:00:00Z"
}
```

```sh
folio reanchor review PROPOSAL_ID --spec review.json --workspace .folio/demo
folio resolve OLD_ANCHOR --workspace .folio/demo
folio resolve NEW_ANCHOR --workspace .folio/demo
```

Acceptance requires an explicit candidate even when one match exists. The service replays source evidence before saving a new anchor and review. For rejection, set `decision` to `rejected` and omit `selected_candidate`. Each review remains independently addressable. Claims and assessments preserve their original source references.

## Author frame changes and relation proposals

`frame derive --spec FILE` accepts a DerivationSpec: action `merge`, `split` or `transform`; exact input frame IDs; complete output frame definitions; and frame-qualified position mappings. Every input/output position needs explicit correspondence. Same-key revisions require the exact predecessor and next version. New keys start at version 1. The operation retains assumptions, rationale, proposer, aware authorship time and optional run ID. Inputs remain immutable.

`frame relate --spec FILE` accepts a RelationSpec over exact input frames and qualified endpoints. Formal complements and contraries still require their explicit universe, logic and scope. A proposed compatible or productive relation does not become an enforced constraint.

```sh
folio frame derive --spec derivation.json --workspace .folio/demo
folio frame relate --spec relation.json --workspace .folio/demo
folio frame review OPERATION_ID --spec operation-review.json --workspace .folio/demo
folio frame inspect OPERATION_ID --workspace .folio/demo
```

OperationReviewSpec contains `decision`, `reviewer`, `rationale` and aware `reviewed_at` as in the reanchor review, without a candidate field. Independent accepted/rejected reviews yield an explicit conflicting status. Acceptance records a decision; it does not certify a relation or modify any Frame.relations.

`configuration compare LEFT_ID RIGHT_ID --workspace DIR` composes both saved configurations and returns exact added/removed qualified positions, continuous axis values, active conditions and constraints. It does not rank truth, desirability or quality.

## Transport the complete retained workspace

```sh
folio bundle export --workspace .folio/demo --output first.zip
folio bundle export --workspace .folio/demo --output second.zip
folio bundle inspect first.zip
folio bundle import first.zip --destination restored-demo
folio verify --workspace restored-demo
```

An unchanged workspace produces identical archive bytes. Bundle format `0.2` includes all retained objects, including history and unreferenced blobs. Import validates names, sizes, checksums, canonical schemas, complete required references and source replay. It synchronizes the staging root and checks its directory identity before renaming it. Both operations preserve existing destinations, including paths that appear during publication. A failed import before the rename may retain diagnostic staging named in `BundleImportError`. After publishing the archive, export removes its temporary name before synchronizing the destination directory. If export cleanup or directory synchronization fails after publication, `BundleExportPublicationError` identifies the archive. `BundlePublicationError` identifies an imported workspace if synchronization fails after its rename. Each error reports that durability is unverified. Import publication requires supported macOS or Linux nonreplacing rename primitives.

The manifest binds the observed object set and source versions. Filesystem snapshot semantics, encryption, and scientific completeness require separate controls. Review [privacy](privacy.md) before sharing a bundle or viewer.
