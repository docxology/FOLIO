# Manuscript figures

The PNGs are for Markdown previews. The matching single-page PDFs preserve text, lines, and marks as vectors for print. Figures draw from retained case inputs and measured benchmark receipts so readers can regenerate them.

Black typography and neutral rules establish the reading order. Red draws attention to the evidence, change, or result named in each panel. Labels, shapes, and line styles identify the states and categories in grayscale.

## Architecture overview

`folio-architecture-overview.svg` shows how material moves from immutable sources through the store and inquiry records into the CLI, dashboard, and exports. A grouped registry below the flow lists the retained record kinds. The renderer measures every text run with DejaVu metrics and checks XML validity, text collisions, box containment, arrow clearance, and agreement with `src/folio/record_types.py`.

```sh
uv run --no-project --python 3.13 --with matplotlib==3.11.2 python docs/figures/render_architecture_svg.py
uv run --no-project --python 3.13 --with matplotlib==3.11.2 python docs/figures/render_architecture_svg.py --check-only
```

Python 3.13 and 3.14 produce identical bytes.

## Graphical abstracts

The cover connects document citation and P3IF comparison to the same local inquiry and review workflow. Four portrait plates follow on PDF pages 2 through 5. The cube on page 2 explains how P3IF places declared relationships on categorical axes. The graph on page 3 traces a changed endpoint to its original JSON citations. The inquiry diagram follows a revision through separate reviews, and the performance page pairs labeled timing and work axes with exact replay outcomes. [P3IF cube](../frontmatter/p3if-cube.md) · [P3IF citation plate](../frontmatter/p3if.md) · [Inquiry plate](../frontmatter/inquiry.md) · [Evaluation plate](../frontmatter/verification.md)

The technical reference includes three companion plates on byte and codepoint coordinates, assessment lineage, and the units used for software replay and the matched reader comparison.

Set `plot_python` to the interpreter in the pinned Template environment before running the plotting commands. Its lock fixes Matplotlib and the dependencies used to generate the vector and raster files. [Pinned figure and PDF procedure](../reproducibility.md#regenerate-the-figures-and-pdf)

```sh
"$plot_python" docs/figures/render_graphical_abstracts.py
"$plot_python" docs/figures/render_p3if_abstract.py
"$plot_python" docs/figures/render_inquiry_abstracts.py
```

## Manuscript figures

- **Record architecture** shows the retained record groups and the views built over them. [Architecture](../architecture.md)
- **Snapshot replay** uses two small synthetic JSON fragments to show why Unicode codepoint and UTF-8 byte indexes can differ. It distinguishes a retained quotation from a confirmed absence. [P3IF interchange and replay](../p3if.md)
- **Ordinal transition** aligns the Property, Process, and Perspective endpoints of one synthetic relationship before and after a rewire. The first two endpoints change, and the Perspective remains fixed. Before and After identify comparison order. [P3IF change navigation](../p3if.md#explore-a-transition-and-cite-a-change)
- **Assessment lineage** uses the synthetic worked example to trace two inquiry versions and four assessment successors. A badge under each step gives the reviewer decision that step carries: **Unreviewed**, **Changes requested**, a revision that **Starts unreviewed**, and **Approved**. The lettered labels represent retained objects, and the roles are simulated. The two ranges are half-open Unicode codepoint intervals in that example. [Live assessment revision](../live-authoring.md#add-evidence-and-respond-to-changes-requested)
- **Worked inquiry** draws both quotations directly from the executable synthetic fixture. It separates exact evidence, attributed claims, scoped observations, and review decisions before giving the qualified editorial decision. Decision badges mark R1 **Changes requested** and R2 **Approved**. The lettered record IDs are symbolic. [Exact text fixture](../../examples/worked-inquiry.txt) · [Manuscript](../manuscript.md)
- **Scope projection** shows the approved judgment of the worked example as each inquiry version reports it after the approval. Viewing I1 it is `projected` with witness q2 outside the selection, and viewing I2 it is `authored_here`. The plotted values are typed in the generator, and the executable example asserts the same values on every run. [What each inquiry shows](../manuscript.md#the-updated-judgment-in-two-inquiry-scopes)
- **Evidence states** separates three independent vocabularies of missing or qualified evidence, read column by column, with verified presence as the reference outcome. Source replay can be `unavailable`, a `mismatch`, or a `verified absence` with a null span. An assessment position can be unassessed (`not_assessed`), `not_observed`, or `abstained`. A P3IF relationship score can be omitted, explicitly `null`, or a reported zero. Only a verified source can supply an absence verdict. [Assessment contracts](../contracts.md#assessments-and-policies) · [P3IF exact citations](../contracts.md#p3if-exact-citations)
- **Navigation methods** compares direct pointers and stable-ID discovery on identical deterministic citation requests. Both paths share the same prepared index and exact receipt construction. [Navigation benchmark](../benchmark-data/p3if-navigation.json)
- **Navigation performance** groups cases by domain and shows both declaration counts and the median within-repeat wall time difference after preparation. [Navigation samples](../benchmark-data/p3if-navigation-samples.json)
- **Navigation at larger declaration counts** shows declarations examined and median post-preparation wall time for both reader paths on the original and expanded arrays. Both sizes use the same fixture pairs and citation requests. [Declaration-scale benchmark](../benchmark-data/p3if-navigation-scale.json)
- **Workspace scaling** shows median and empirical upper-tail latencies for exact search, PDF citation replay, inspection, verification, and offline export. [Workspace benchmark](../benchmark-data/folio.json)

Generate the article figures from the repository root.

```sh
"$plot_python" docs/figures/render.py
"$plot_python" docs/figures/render_benchmarks.py
```

The benchmark renderer reads the measured receipts. Use `--output /path/to/figures` to regenerate the assets into a clean directory for comparison. [Repeat the measurements](../reproducibility.md#run-the-current-benchmarks)

## P3IF and FOLIO

- **P3IF and FOLIO boundary** shows a declared triad and the handoff from P3IF's public graph contract and comparison to FOLIO's local source and review records. [Operator guide](../p3if.md)
- **A04 snapshot delta** shows a stable relationship whose property endpoint changes to a different ID with the same label. The three pointer rows keep the **Before (baseline)** and **After (comparison)** roles paired, and a null side reads as a verified absence. The footer names both source digests. [Bundled case references](../../tests/fixtures/p3if-public/case-manifest.json)
- **P3IF inquiry handoff** separates the checks that retain the paired relationship anchors from the attributed tasks of scoping an inquiry, authoring an assessment, and recording a simulated approval. [Comparative inquiry audit](../p3if.md#audit-a-comparative-inquiry)
- **Teaching thread** carries A04 and the synthetic worked inquiry through the same five steps: exact evidence, inquiry scope, assessment, reviewer decision, and retained result. It contrasts P3IF's ordered Before and After stages, which carry no acquisition time, with the UTC timestamps on FOLIO's runs, reviews, actions, and outcomes. [Manuscript teaching thread](../manuscript.md#an-evidence-chain-shared-by-both-cases)

Regenerate all four pairs from the bundled public A04 projection and the synthetic worked-inquiry spans.

```sh
"$plot_python" docs/figures/render_p3if.py
```

Supply `--case-manifest /path/to/navigation-case-manifest.json` and `--a04-dir /path/to/A04` together to replay the bundled projection independently against both exact public source files. The renderer checks the source and manifest SHA-256 values, literal pointer values, both span encodings, complete quotation SHA-256 values, verified null sides, and the fixed process and perspective. Use `--output` for a clean build directory. [Benchmark procedure](../reproducibility.md#run-the-current-benchmarks)
