# Evaluating Citation Fidelity and Performance

The software checks verify exact sources and review records. The benchmarks measure the work performed by the current implementations on named inputs. The unit of measurement determines the claims each result can support. [Reproduction procedures](reproducibility.md)

| Evidence | Unit of observation | What the result supports |
| --- | --- | --- |
| Contract tests and worked inquiries | Test case or simulated review sequence | Preservation of exact bytes, scope, assessment lineage, and recorded decisions |
| FOLIO workspace benchmark | Operation within a named workload | Run-level cost for the tested operations, corpus sizes, and machine |
| P3IF replay benchmark | Citation side in a declared source and replay workload | Exact resolution and its observed cost in the tested workspaces |
| P3IF navigation benchmark | Task evaluated with a supplied location and through discovery | Difference in lookup work and time for the same proof task |
| P3IF declaration-scale benchmark | The same synthetic suite at two array sizes | The change in indexed size, lookup work, and elapsed time on the matched proof tasks |
| Proposed human comparison | Reviewer or team by assigned task | A future test of whether the workflow helps readers recover consequential evidence or revise a judgment |

## Software Contracts and Review Lineage

Use the locked tests for contracts and exercise the CLI or dashboard operation involved in an operational claim. Record the inspected revision, workspace, and outcome. A successful verification refers to the inputs and dependency closure observed during that operation. [Locked software checks](reproducibility.md#prepare-a-clean-folio-checkout)

| Test question | Deliberate perturbation | Independently checkable outcome |
| --- | --- | --- |
| Does the exact quote replay? | Insert a visually similar Unicode sequence, shift an array, or change line endings | Recompute raw and extracted hashes, then check the declared interval against the original snapshot. |
| Does the record preserve review lineage? | Request changes, add an anchor through an inquiry successor, and revise the assessment | Inspect retained predecessor IDs, the unchanged target and frame, the revised run and evidence, and the separate fresh review. |
| Which result does the source support? | Remove source bytes, alter a retained input, or request a declaration known to be absent | Missing material or backend yields unavailability. A failed integrity check yields mismatch. An admitted snapshot with no requested declaration can yield verified absence. |
| Does reuse preserve the result? | Edit a stored record, replace a source or text object, or change parser availability between two reads | Changed records are read and hashed again. A completed search over the same verified inputs and scope returns the same exact hits after caches are cleared. |
| Can the edition be rebuilt? | Rebuild from a fresh checkout with the pinned renderer and committed vector figures | Confirm the expected figures, contents, supplements, bookmarks and revision-bound links. Compare PDF bytes with the renderer, fonts, and toolchain held fixed. |

The scripted inquiry checks that the original target and frame survive a revision, the added witness belongs to the expanded scope, and approval attaches to the intended successor. Its synthetic roles make the review sequence repeatable. The edited wording attributes a proposed explanation to the passage that names it. A comparison with human reviewers would require an independently specified rubric for judging the wording and its evidential scope. [Reproducible walkthrough](reproducibility.md#replay-the-worked-inquiry)

For a source regression, include supplementary Unicode codepoints, combining marks, CRLF, and repeated quotations at distinct offsets. For P3IF, include a reordered array, a removal, a byte-identical pair, an encoding-only pair, and unavailable source material. A verified absent declaration has a null span bound to a verified source. An unavailable or mismatched source has no valid presence verdict. Follow the independent byte-slice check for each present side. [P3IF replay procedure](p3if.md#verify-citations-from-a-retained-snapshot)

## Current Benchmark Methods

### FOLIO workspace operations

The workspace benchmark uses synthetic, format-balanced corpora of 80, 240, and 480 documents. One timed search traverses the public continuation pages as needed and checks the full corpus in both cache conditions. Each page must agree on the workspace digest, and the assembled coverage must be contiguous and fully verified. The result contains four exact hits for the selected phrase and none for the absent phrase, in the same order across conditions. Anchor replay uses the same saved span across conditions. As the corpus grows, the inquiry still selects four anchors. Structured intake starts each sample with an initialized empty workspace, and the worked inquiry includes loopback service setup and teardown.

Compare median and 90th percentile latency within the same operation, corpus size, and cache condition. The workspace receipt records the measured samples and coverage. The article presents the timing comparisons at each size. [Benchmark procedure](reproducibility.md#run-the-current-benchmarks) · [Workspace measurements](benchmark-data/folio.json) · [Article results](manuscript.md)

### P3IF citation replay

The replay benchmark measures separate API phases in fresh workspaces. It times pair import, a bounded transition page, replay of all requested citation sides, evidence retention for pairs with events, and workspace verification. Correctness is determined for each side by comparing the source and proof fields with its fixture expectations. A verified absence requires the admitted source and a null span. Comparing medians and empirical 90th percentiles by case and phase keeps the timed workload attached to its inputs, event counts, and citation denominators. [Bundled replay procedure](reproducibility.md#replay-the-public-p3if-cases) · [Replay measurements](benchmark-data/p3if-replay.json)

The same four fixture pairs account for 20 distinct citation sides, including four expected absences. The 210 measured repetitions per pair yield 840 fresh workspaces and 4,200 citation checks across the measured repetitions. The increase is in repetitions of the same inputs. Per-case timings and phase samples are in the receipt. [Replay measurements and samples](benchmark-data/p3if-replay.json) · [Article results](manuscript.md)

### P3IF navigation through the same source

The paired benchmark compares supplying a source location with discovering the declaration by stable ID. Both modes assemble the same proofs after building a shared index. The workload contains 16 distinct pairs and 76 citation sides, with 45 usable location hints. Each full pass requires 141 operations through discovery or 96 with the available hints.

The runner compares 320 measured paired rounds after six warmup rounds, with 256 passes per arm batch. Each paired round sums the per-case wall times after normalizing by the passes in each batch. The repeated rounds improve the characterization of timing variation over the same case suite. The timed operations cover in-memory lookup and proof assembly. Source intake, index construction, and independent grading sit outside the timed interval. [Benchmark procedure](reproducibility.md#run-the-current-benchmarks) · [Navigation measurements](benchmark-data/p3if-navigation.json) · [Article results](manuscript.md)

### Larger P3IF declaration arrays

The scale benchmark keeps the same requested IDs and original quotation bytes. It intersperses generated declarations shared across both sides of each pair, preserving the recorded changes and the availability of pointer hints. The enlarged arrays are about ten times the original size. The measurements interleave both sizes under a shared timing protocol. Compare the declarations touched and paired wall times at each size. The graphs are synthetic, and the timed interval begins after the index exists. [Scale measurements](benchmark-data/p3if-navigation-scale.json) · [Reproduce the expanded inputs](reproducibility.md#expand-the-declaration-arrays)

## Design a human comparison

One comparison could measure whether a location aid helps readers recover the requested source occurrence under matched reader conditions. A separate comparison could assess revised wording in FOLIO and a versioned document workflow using the same review materials. The first can use an exact citation key. The second needs a rubric for attribution and evidentiary scope, independent ratings, and preserved disagreement.

Sample reviewers and documents together, record the assignment unit and incomplete tasks, and account for shared reviewers, teams, or source families. The software receipts can document the evidence available in each task. The quality of the human judgment would be a new observation. [Artstein and Poesio, 2008](https://doi.org/10.1162/coli.07-034-r2) · [Westfall, Kenny, and Judd, 2014](https://doi.org/10.1037/xge0000014)

## Overview plates

Three overview plates summarize citation replay, assessment lineage, and the boundaries between the evaluations. The replay and lineage plates use synthetic inputs.

![Red marks the exact JSON value at `/properties/0` and its two half-open ranges, measured in Unicode codepoints and UTF-8 bytes. The preceding π occupies one codepoint and two bytes, shifting each byte offset by one. The quotation hash appears as an abbreviated SHA-256. A verified absence records a null span with the checked snapshot digest.](figures/graphical-source-replay.png)

![Read each row from inquiry scope to assessment to recorded review. In the upper row, I1 selects q1 and R1 requests changes to A1. The red arrows show I2 adding follow-up q2 and A2 responding to R1. A2 still targets q1 and cites q2 as evidence. R2 approves the revised wording. The labels are symbolic and the reviewer is simulated.](figures/graphical-review-lineage.png)

![Each row pairs a software check with its observation unit. Citation replay counts checked sides across repetitions of the same fixture pairs in fresh workspaces. The navigation benchmark compares declaration discovery with supplied locations in paired rounds after index construction. The highlighted row lists synthetic corpus sizes in documents and observations per FOLIO timing series. Human review quality is a separate outcome.](figures/graphical-evidence.png)
