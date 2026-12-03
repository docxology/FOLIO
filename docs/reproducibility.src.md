# Reproducing the Evidence and Edition

Start with the FOLIO checkout. The examples exercise exact citation and review, and the benchmarks measure the current software on named inputs. Keep each new timing receipt separate from the measured data used to build this edition.

## Verify FOLIO and the Worked Inquiry

### Prepare a clean FOLIO checkout

Use the FOLIO source revision named by the edition, with Python `3.13+` and `uv`. Run the command blocks from the repository root in the same shell so that the paths set in one block are available to the next. The setup below creates a temporary directory with a physical path because the workspace store refuses to traverse symbolic links. [Installation and platform requirements](api.md#install-a-built-wheel)

```sh
uv sync --frozen
uv run --frozen python docs/hydrate_manuscript.py --check
uv run --frozen pytest
folio_run=$(cd "$(mktemp -d)" && pwd -P)
```

The first checks cover the hydrated prose and software contracts. PDF citation replay uses the retained parser identity and the pinned `pypdf` release {{pdf.pin}}. The focused tests exercise repeated quotations, parser versions, source changes, unavailable inputs, and inquiry coverage. They compare completed cold and warm outputs and check that an input changed during replay cannot support a successful result. [Source extraction policies](sources.md#extraction-policies) · [Byte closure and citation contracts](contracts.md) · [Vendored P3IF canonicalization](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/src/p3if/interchange.py)

```sh
uv run --frozen pytest tests/test_source_verification.py \
  tests/test_incremental_cache_and_search.py tests/test_identity_examples.py \
  tests/test_inquiry_scope.py
```

### Replay the worked inquiry

The executable walkthrough uses the supplied synthetic note. It checks both exact quotations, the preserved target and frame, the inquiry and assessment predecessors, the final review, and the scope reports after approval. The command below retains the workspace for inspection. If you omit `--workspace`, the script uses a temporary workspace and emits the same receipt fields. [Exact text fixture](../examples/worked-inquiry.txt) · [Executable walkthrough](../examples/worked_inquiry.py)

```sh
uv run --frozen python examples/worked_inquiry.py --workspace "$folio_run/worked" \
  > "$folio_run/worked-review.json"
uv run --frozen folio verify --workspace "$folio_run/worked"
```

Check `workspace_verified: true` and the sequence `unreviewed → changes_requested → unreviewed → approved` in `assessments`. In `scope_reports_after_approval`, the initial inquiry reports the approved assessment as `projected`, with the follow-up outside its selection. The successor reports the same assessment as `authored_here` and names the selected follow-up. The fixed checks concern the exact wording and its scope. The receipt assigns run and review IDs for each execution, and the author and reviewer roles are simulated.

### Review the inquiry in the dashboard

For an independent authoring run, ingest the same fixture into another fresh workspace. The command sequence saves the returned document ID and uses it to create the anchors. Open the loopback URL printed by the last command.

```sh
workspace="$folio_run/dashboard"
uv run --frozen folio source ingest examples/worked-inquiry.txt \
  --workspace "$workspace" > "$folio_run/source-receipt.json"
document_id=$(uv run --frozen python -c \
  'import json, sys; print(json.load(sys.stdin)["document_id"])' \
  < "$folio_run/source-receipt.json")
uv run --frozen folio register examples/trial-frame.json --workspace "$workspace"
uv run --frozen folio anchor "$document_id" 0 51 --workspace "$workspace"
uv run --frozen folio anchor "$document_id" 52 114 --workspace "$workspace"
uv run --frozen folio serve --workspace "$workspace" --write
```

- **Create the inquiry.** Select the retained document, the `trial-explanations` frame, and only the `[0, 51)` anchor. Ask whether the retained passage names natural recovery as a possibility, keeping that question separate from causal identification.
- **Assess and request changes.** Record **Natural recovery** as **Not observed** for that target. Choose **Changes requested** and ask the assessor to consider the follow-up. Identify simulated reviewer roles when running the exercise alone.
- **Add the follow-up and revise.** Select **Add exact passage to inquiry**, verify the follow-up at `[52, 114)`, and save the inquiry successor. Revise the earlier assessment for the same target and frame. Record **Observed** and cite the follow-up as the contextual witness. Publish the revision and confirm that it starts unreviewed.
- **Decide the review.** Check the revised citations and record **Approved** because the wording preserves the follow-up's qualification. In a separate terminal, return to the FOLIO root and set `workspace` to the dashboard workspace path. Set the identifiers below to the records from this run.

```sh
uv run --frozen folio resolve "$FOLLOW_UP_ANCHOR_ID" --workspace "$workspace"
uv run --frozen folio inquiry inspect "$NEW_INQUIRY_ID" --workspace "$workspace"
uv run --frozen folio provenance trace "$FINAL_REVIEW_ID" --workspace "$workspace"
uv run --frozen folio verify --workspace "$workspace"
```

The resolved quotation excludes the terminating newline. The final review points to the revised assessment and retains its run and observation references. Following the chain reaches the changes-requested decision and original assessment. The initial inquiry keeps its original membership, with the approved judgment labelled `projected`. Tracing reports `integrity_checked: false` because it follows stored links. Resolution and workspace verification independently check the retained source. [Live authoring guide](live-authoring.md)

## Verify the Public P3IF Evidence

### Replay the public P3IF cases

The bundled fixtures retain original synthetic snapshots and expected results from the public P3IF case suite at revision `9c7df292e68c8593c9ac7595936fa6afbeff7c89`. The P3IF MIT license accompanies the vendored implementation. [Public case suite](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/docs/manuscript/navigation-case-manifest.json) · [Bundled fixture manifest](../tests/fixtures/p3if-public/case-manifest.json) · [P3IF MIT license](../src/folio/_vendor/P3IF-LICENSE)

The regression imports A01, A04, A09, and A13 into fresh workspaces and compares exact exports, transition events, source digests, pointers, codepoint and UTF-8 byte intervals, and quotation digests. An absent declaration requires a verified source digest and a null span. The test checks that read-only operations preserve the imported record bytes.

```sh
P3IF_CASES=tests/fixtures/p3if-public \
  uv run --frozen pytest tests/test_p3if_public_parity.py -k public_sources_and_citations
```

A01 and A09 exercise contextual citations with empty transition results. A04 and A13 exercise replacements and relationship rewires. The test runner checks each case against its expected proof and transition. For the vendored P3IF interface `e3bf81edd60439a227d04a84f2505c31ca6138e7`, set `FOLIO_P3IF_VENDOR_SOURCE` to a public checkout at that revision and run the same test file without the test filter.

### Trace A04 into an inquiry

Use the two bundled snapshots to follow the property replacement and the retained relationship's rewire. The handoff verifies all expected events and retains the exact relationship values as two native anchors. The comparative inquiry audit checks both citations in the reviewed assessment. The approval uses a simulated reviewer role. [Comparative inquiry audit](p3if.md#audit-a-comparative-inquiry)

```sh
public_vectors=tests/fixtures/p3if-public
uv run --frozen python examples/p3if_handoff.py \
  "$public_vectors/A04/before.json" "$public_vectors/A04/after.json" \
  > "$folio_run/a04-handoff.json"
python3 examples/verify_p3if_citation.py \
  --manifest "$public_vectors/case-manifest.json" \
  --source "$public_vectors/A04/before.json" --case A04 --kind relationship \
  --id 9facc6b7-ad5f-4138-968f-d3ccc87c74f7 --side before
```

The handoff receipt reports `classification: declared_change`, `workspace_verified: true`, and `inquiry_audit.review_status: approved`. The receipt locates the relationship at `/relationships/42` in the baseline and `/relationships/28` in the comparison. The standalone checker should return `result: verified` and `pointer: /relationships/42`. It compares the original bytes against the expected fixture result and accepts an optional `--proof` JSON file from `folio p3if source-citation`. Its absence outcome is specific to the kind and ID in the verified snapshot. [Exact proof replay from the command line](p3if.md#check-a-proof-against-the-external-key)

## Run the Current Benchmarks

Run benchmarks from the FOLIO root with the locked environment. Treat machine, interpreter, input counts, and workload settings as part of each timing receipt. Preserve the outputs from each run separately. [Benchmark methods](evaluation.md#current-benchmark-methods)

### Measure FOLIO workspace operations

```sh
uv run --frozen python examples/benchmark_folio.py --sizes 80 240 480 --samples 12 \
  --output "$folio_run/folio.json" --raw-output "$folio_run/folio.raw.json"
```

The generated corpora balance UTF-8 text, Markdown, DOCX, and PDF. Increasing the corpus size expands the source search and verification workloads. Inquiry inspection and rendering still use the same selected passages. The benchmark distinguishes empty and primed FOLIO process caches for live search and anchor replay, with the operating-system page cache left in its ordinary state. It also measures ingestion, inquiry inspection, workspace verification, offline publication, and the worked inquiry.

One timed search includes all pages needed to complete the corpus search through FOLIO's public document continuation. The checks require the same workspace digest across pages, contiguous document coverage, and verified coverage with every region available. The aggregated result preserves all codepoint coverage and the ordered exact hits in both cache conditions. Compare wall-clock samples within each operation, corpus size, and cache condition. [Measured workspace receipt](benchmark-data/folio.json) · [Workspace timing samples](benchmark-data/folio-samples.json)

The workspace timing receipts name the private measurement commit `fa143f99af2a846a61aa774fb81841e2fe007c60`. The public snapshot has its own commit. Its `src/` Git tree matches `implementation_tree`, and the SHA-256 digests of `examples/benchmark_folio.py` and `uv.lock` match `script_sha256` and `uv_lock_sha256`. The runner's digest of tracked paths and their content hashes covers `src/`, `pyproject.toml`, `uv.lock`, and the worked inquiry inputs. It matches `benchmark_input_sha256` in the receipts. [Benchmark runner](../examples/benchmark_folio.py) · [Measured workspace receipt](benchmark-data/folio.json)

### Measure P3IF citation replay

```sh
uv run --frozen python examples/benchmark_p3if_replay.py --samples 210 \
  --output "$folio_run/p3if-replay.json"
```

The runner rotates the order of the same four fixture pairs and starts each case in a fresh workspace. One warmup per case precedes the measured rounds. The FOLIO API timings separate pair import, the bounded transition page, citation replay, retention of changed evidence where applicable, and workspace verification. The assertions check byte-identical exports, expected transition events, exact citation proofs, and the quotation of each retained anchor. The receipt reports phase samples and keeps the fixture-level present and absent counts separate from the number of repetitions. [Measured replay receipt and samples](benchmark-data/p3if-replay.json)

### Compare supplied locations with discovery

For the edition's navigation workload, regenerate the full synthetic case suite from the public P3IF input revision and check the resulting manifest. Use a separate checkout for the generator. The FOLIO benchmark runs back at the FOLIO root.

```sh
case_dir="$folio_run/navigation-cases"
fixture_checkout="$folio_run/p3if"
git clone https://github.com/docxology/p3if.git "$fixture_checkout"
git -C "$fixture_checkout" checkout --detach 9c7df292e68c8593c9ac7595936fa6afbeff7c89
(
  set -e
  cd "$fixture_checkout"
  uv run --frozen --python 3.13 python scripts/citation_cases.py "$case_dir" \
    --specification docs/manuscript/navigation-case-spec.json
  cmp "$case_dir/case-manifest.json" docs/manuscript/navigation-case-manifest.json
)
uv run --frozen python examples/benchmark_p3if_navigation.py \
  --cases "$case_dir" --repeats 320 --warmups 6 --passes-per-batch 256 \
  --output "$folio_run/p3if-navigation.json" \
  --raw "$folio_run/p3if-navigation.raw.json"
```

The runner rotates case order and alternates the arm order for each case over rounds. Each timed batch repeats the same case within one arm and reports time per pass. The measured interval covers in-memory navigation and proof assembly after the shared index has been built. Read pointer lookups, stable-ID finds, and examined declarations per case pass separately from elapsed time. Set `--check` to validate the proofs without collecting times. With `--cases` omitted, the runner uses the smaller bundled fixture set. [Measured navigation receipt](benchmark-data/p3if-navigation.json) · [Paired timing samples](benchmark-data/p3if-navigation-samples.json)

### Expand the declaration arrays

Reuse the full case directory generated above. The scale runner adds deterministic declarations to both sides of each pair so the changed events and requested IDs carry over. It verifies the translated exact proofs and interleaves the original and expanded case sizes during measurement. Supply a fresh `--generated-cases` directory to retain the expanded snapshots and reference manifest for inspection.

```sh
uv run --frozen python examples/benchmark_p3if_navigation_scale.py \
  --cases "$case_dir" --generated-cases "$folio_run/navigation-expanded" \
  --repeats 32 --warmups 6 --passes-per-batch 128 \
  --output "$folio_run/p3if-navigation-scale.json" \
  --raw "$folio_run/p3if-navigation-scale-samples.json"
```

The receipt records the actual indexed declaration counts and source sizes. Both size groups measure lookup and proof generation after source preparation. [Scale measurements](benchmark-data/p3if-navigation-scale.json) · [Scale proof receipts and timing samples](benchmark-data/p3if-navigation-scale-samples.json)

The measurements in this edition use affinity to one logical CPU on a Linux host. The commands can run without explicit affinity. A new receipt records its own execution environment, and its timing values will reflect that environment.

## Regenerate the figures and PDF

Install Pandoc, XeLaTeX and the TeX packages specified in the build guide. Provision the public Template renderer `3c5a577b568e005406ff9521e8af1f55b557a7af` and its locked Python environment. Set `template_dir` to that checkout. Use the same environment to regenerate the figures, so repeated builds use the same plotting dependencies. [Environment and build steps](manuscript/README.md#build-the-manuscript-pdf)

### Rebuild the figures

The plotting commands use the figure inputs committed with the edition, including the measured benchmark receipts and the A04 fixture data. A04 figures display the first {{figure.digest_prefix}} hexadecimal digits of the full source hashes. The standalone portrait plates introduce the P3IF cube, the handoff to exact citation, the FOLIO inquiry, and the evaluation. The PNG assets serve Markdown, the vector PDFs serve the print edition, and the generated SVG serves the repository overview. [Figure sources and verification options](figures/README.md)

```sh
plots="$folio_run/figures"
plot_python="$template_dir/.venv/bin/python"
"$plot_python" docs/figures/render.py --output "$plots"
"$plot_python" docs/figures/render_benchmarks.py --output "$plots"
"$plot_python" docs/figures/render_p3if.py --output "$plots"
"$plot_python" docs/figures/render_graphical_abstracts.py --output "$plots"
"$plot_python" docs/figures/render_p3if_abstract.py --output "$plots"
"$plot_python" docs/figures/render_inquiry_abstracts.py --output "$plots"
"$plot_python" docs/figures/render_architecture_svg.py \
  --output "$plots/folio-architecture-overview.svg"
(
  set -e
  for figure in docs/figures/*.pdf docs/figures/*.png docs/figures/folio-architecture-overview.svg; do
    cmp "$figure" "$plots/${figure##*/}"
  done
)
```

The comparisons are against the files already committed with the edition. A missing figure fails the comparison. When PDF or PNG bytes differ, record the renderer, plotting environment, fonts, and toolchain versions alongside the result before comparing a particular panel with its recorded inputs.

### Render and verify the edition

From the clean, committed FOLIO revision, run the driver with the pinned renderer. The build checks the cover, opening plates, order of the article and supplements, internal navigation, and source links before it writes the final PDF. The second build tests byte equality with the same TeX tools and fonts. The standalone check reports the page count and the numbers of internal and revision-pinned links for the selected PDF. Read the result to assess the plates and captions at their printed size.

```sh
uv run --frozen python docs/build_pdfs.py --template-root "$template_dir" "$folio_run/pdf"
uv run --frozen python docs/build_pdfs.py --template-root "$template_dir" "$folio_run/pdf-repeat"
cmp "$folio_run/pdf/FOLIO-Manuscript.pdf" "$folio_run/pdf-repeat/FOLIO-Manuscript.pdf"
uv run --frozen python docs/check_manuscript_pdf.py "$folio_run/pdf/FOLIO-Manuscript.pdf" \
  --revision "$(git rev-parse HEAD)"
```

## Artifact and access register

The printed edition links to its exact FOLIO revision in the publicly viewable source repository. Cite the software creator and revision separately from the particular scripts, records, and data used in a check. [Software citation principles](https://doi.org/10.7717/peerj-cs.86) · [Software source identification](https://doi.org/10.1109/MCSE.2019.2963148)

| Claim or artifact | Inputs and access | Expected check |
| --- | --- | --- |
| Worked review chain | FOLIO software version {{software.version}} at the printed revision, with a synthetic source, declared frame, and runnable example | Exact quotations, stable original target, later witness, separate decisions, and both inquiry scope reports |
| Exact P3IF declaration citation | Original public case sources and expected results bundled in the checkout | Match the source digest, pointer, both intervals and quotation digest, or verify absence with a null span |
| FOLIO and P3IF benchmark receipts | Runnable scripts, generated corpora or bundled fixtures, and the measured receipts checked into FOLIO | Repeat the named workloads, check the expected proof or output, and compare timing distributions with their environments recorded |
| Figures and integrated manuscript PDF | FOLIO source, measured inputs, case fixtures, and the pinned public Template renderer | Rebuild the figures and PDF, verify navigation and source links, and compare bytes under the same toolchain |

### Keep the verification record

For a check used in a review, keep the FOLIO revision, source version or digest, parser identity, inquiry scope, and result together. The receipt should identify the command or test used and the expected artifact. A verified quote binds its bytes to a retained representation and location. A verified absence refers to a declaration in a specific admitted snapshot. Missing inputs and mismatched digests withhold that finding. A review decision records who accepted the scoped wording and their rationale. The quality of the underlying claim still depends on the evidence and analysis.

The workspace, generated views, and receipts can disclose source text, author or reviewer names, and stable source identifiers. Record the receipt's access scope and retain it with the material it describes. If the citation is checked again after a handoff, verify the received representation and recorded parser so that the outcome is tied to the new observation. [Local privacy and artifact exposure](privacy.md)
