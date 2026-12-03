# Reproducible examples

Run these examples from a synchronized FOLIO checkout. Each uses synthetic or public source material. [First-time setup](../README.md#start-locally)

| Goal | Example |
| --- | --- |
| Inspect a reported outcome and competing explanations | [Synthetic trial viewer](#export-the-synthetic-trial) |
| Record a proposed reading, a review decision and the resulting observation | [Trial action](#record-and-review-a-trial-action) |
| Validate a higher-order constraint or a continuous configuration | [Frame and configuration examples](#check-frames-and-configurations) |
| Compare an inquiry before and after an assessment revision | [Reviewed text inquiry](#work-through-a-reviewed-inquiry) |
| Reproduce a P3IF graph change with exact original citations | [P3IF handoff](#follow-a-public-p3if-revision-into-a-reviewed-inquiry) |

## Export the synthetic trial

[`trial-inquiry.json`](trial-inquiry.json) names the demo's deterministic document, three anchors and explanatory frame.

```sh
uv run folio demo --workspace .folio/demo
uv run folio inquiry create --spec examples/trial-inquiry.json --workspace .folio/demo
# Use the returned inquiry_id:
uv run folio render INQUIRY_ID --workspace .folio/demo --output trial.html
```

The export retains observed, not observed and explicitly not assessed cells, evidence dependence, unreviewed manual provenance, and editorial denominators. Use a new output path when regenerating a snapshot. [Quickstart with automatic ID selection](../README.md#start-locally)

[`trial.md`](trial.md) is the synthetic passage. [`trial-frame.json`](trial-frame.json) describes overlapping causal explanations. The CLI demo adds separate outcome, uncertainty and baseline-explanation claims, contextual evidence, exact anchors and unreviewed manual annotations.

## Record and review a trial action

Use the workspace from the synthetic trial above. The example specs contain the inquiry, frame, evidence and review IDs produced by this exact sequence.

```sh
uv run folio action propose --spec examples/trial-action.json --workspace .folio/demo
# Use the action_id from the proposal receipt for ACTION_ID in the next commands.
uv run folio action review ACTION_ID --spec examples/trial-action-review.json \
  --workspace .folio/demo
uv run folio action record-outcome ACTION_ID --spec examples/trial-action-outcome.json \
  --workspace .folio/demo
uv run folio action inspect ACTION_ID --workspace .folio/demo
```

Inspection shows the review decision and the retained outcome's `review_status_at_recording`. Both read `accepted` in this example. [Action models and workflow](../docs/actions.md)

## Check frames and configurations

`conflicting-configuration.json` selects all three trial explanations under an explicit budget constraint allowing at most two investigative tracks. Every pair is allowed; the full combination fails. The failed configuration does not invalidate the underlying hypotheses.

The `frames/` library includes positive color descriptions (not exhaustive), a separately scoped red/not-red complement (not red/green), a proposed Blakean productive tension (not formal exclusion), and an explicit continuous investigation-budget axis. These are editable inquiry instruments with examples and boundaries, not universal ontological facts. Uncertainty about a color belongs in assessment state rather than being silently assigned “not red.”

```sh
uv run folio validate examples/frames/red-complement.json
uv run folio register examples/frames/red-complement.json --workspace .folio/library
uv run folio compose examples/continuous-configuration.json --frames examples/frames/budget-continuum.json
```

Continuous measurement is supported for configuration validation. Continuous-position assessment and numeric aggregation are future work; no automatic conversion into discrete categories is made.

`invalid-assessment.json` is intentionally malformed and must fail schema validation. It is an adversarial fixture, not a template for valid annotation.

## Check a P3IF citation against the case reference

`verify_p3if_citation.py` uses only the Python standard library. It compares one citation side with the external case manifest and, optionally, with a proof from `folio p3if source-citation`. The bundled public A04 fixture exercises a present side and a verified absence.

```sh
python3 examples/verify_p3if_citation.py \
  --manifest tests/fixtures/p3if-public/case-manifest.json \
  --source tests/fixtures/p3if-public/A04/before.json \
  --case A04 --kind relationship \
  --id 9facc6b7-ad5f-4138-968f-d3ccc87c74f7 --side before
```

The guide shows how to compare the result with a proof from an independently generated copy of the case. [P3IF guide](../docs/p3if.md#check-a-proof-against-the-external-key)

## Measure synthetic workloads

The three benchmark runners exercise local workspace operations, exact P3IF replay, and paired P3IF citation navigation. Each checks the requested outputs and writes machine-readable timing data. [Benchmark commands](../docs/reproducibility.md#run-the-current-benchmarks) · [Recorded measurements](../docs/benchmark-data)

## Work through a reviewed inquiry

The [two-line fixture](worked-inquiry.txt) and [runnable walkthrough](worked_inquiry.py) reproduce the manuscript's example through FOLIO's local authoring service. One passage reports improvement after treatment. A follow-up introduces natural recovery as a possible explanation. The recorded review approves that qualified wording. Causal identification remains open.

```sh
uv run --frozen python examples/worked_inquiry.py
```

The JSON receipt carries both exact quotations, the inquiry versions, all four assessment states, and the final verified contextual citation. `scope_reports_after_approval` shows what the original inquiry and its successor report once the revised assessment is approved. The default run uses a temporary workspace. To inspect the retained objects in the dashboard, supply a fresh workspace and serve it in a separate command.

```sh
example_root=$(cd "$(mktemp -d)" && pwd -P)
uv run --frozen python examples/worked_inquiry.py --workspace "$example_root/workspace"
uv run --frozen folio serve --workspace "$example_root/workspace"
```

Open the printed loopback URL and select **A reported possibility**. Compare the initial inquiry with its successor, replay the follow-up citation, and inspect the final assessment's review history. The two roles are simulated, and the quotation and record checks are real. [Manuscript walkthrough](../docs/manuscript.md#5-worked-inquiries-in-text-and-p3if)

## Follow a public P3IF revision into a reviewed inquiry

Run the handoff with the frozen ScienceResearch A04 fixture pair included in the checkout. The script checks both source hashes before creating a workspace.

```sh
uv run --frozen python examples/p3if_handoff.py \
  tests/fixtures/p3if-public/A04/before.json \
  tests/fixtures/p3if-public/A04/after.json
```

The JSON receipt reports the three graph changes, four exact declaration spans, and two verified absences. It also identifies the inquiry and the current reviewed assessment, with separately verified citations to the two original relationship values. The assessor and reviewer are simulated. To inspect the inquiry in the dashboard, add `--workspace NEW_PATH`, serve that workspace with `uv run --frozen folio serve --workspace NEW_PATH`, and open **Which property changed in case A04?** [Manuscript walkthrough](../docs/manuscript.md#from-p3if-declarations-to-exact-citations) · [Regenerate the public A04 inputs](../docs/p3if.md#follow-a-public-p3if-change-into-folio)
