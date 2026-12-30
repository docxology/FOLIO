# FOLIO

**Frame-Oriented Library of Inquiry Objects**

A local-first Python library and command-line workspace for citable sources, explicit alternative frames, evidence-linked assessments, and accountable inquiry. A folio is a curated, bound, citable collection. FOLIO keeps its source passages fixed while interpretations remain revisable.

**Paper** — Daniel Ari Friedman, *FOLIO for Exact Citation and Traceable Review* (2026). DOI `10.5281/zenodo.24803915` · [Build the manuscript PDF](docs/manuscript/README.md#build-the-manuscript-pdf) · [Article](docs/manuscript.md) · [Reproduction guide](docs/reproducibility.md) · [Citation metadata](CITATION.cff)

![FOLIO architecture with local sources entering a verified object store, exact quotations entering inquiry and review, and recorded decisions reaching the CLI, dashboard, and exports. The registry below groups citation, inquiry, and P3IF records.](docs/figures/folio-architecture-overview.svg)

The architecture diagram traces retained source bytes through the verified store to evidence-linked judgments. The registry below it groups records by role, including the P3IF import that binds an interchange snapshot to its retained source and projected frames. [Architecture](docs/architecture.md) · [Figure generator](docs/figures/render_architecture_svg.py)

The [development version](docs/guides/versioning-and-releases.md) is **2026.12.30**.
The [repository summary](docs/manuscript/README.md#repository-summary) has a separate
PDF and HTML build. See the [release citation](docs/releases/v0.3.0/CITATION.cff)
for the published software.

Version **0.3.0** adds human-authored inquiry actions, independent reviews and recorded outcomes, a reading and review agenda, labeled provenance traversal, and a paginated offline history ledger with exact source-gap excerpts. It also strengthens complete reference-closure validation, source replay and position-level assessment resolution. Structured DOCX/PDF extraction, exact local search, reviewed reanchoring, frame operations, configuration comparison and verified portable bundles remain available.

The registry supports 19 immutable record kinds, including exact P3IF imports. Existing kinds retain their fields, defaults, `schema_version: "0.1"` envelopes and canonical identities. Bundles retain format `0.2`. These software contracts do not establish source truth, corpus completeness, ontology validity or scientific efficacy.

## Start locally

Run this example from a checkout on Linux or macOS with Python 3.13 or later and `uv`. The checkout defaults to Python 3.15. [Install uv](https://docs.astral.sh/uv/)

```sh
uv sync --frozen
uv run folio demo --workspace .folio/demo
uv run folio verify --workspace .folio/demo
uv run folio inquiry create --spec examples/trial-inquiry.json \
  --workspace .folio/demo > .folio/trial-inquiry-receipt.json
inquiry_id=$(uv run python -c 'import json, sys; print(json.load(sys.stdin)["inquiry_id"])' \
  < .folio/trial-inquiry-receipt.json)
uv run folio render "$inquiry_id" --workspace .folio/demo --output .folio/trial.html
```

Open `.folio/trial.html` in a browser. It shows the synthetic trial's exact quotations, the competing causal explanations, and why the natural-recovery position is labeled `not_observed`. The export contains plaintext source data. Choose a fresh output path to render it again. After synchronization, `uv run --offline --no-sync folio …` runs with the prepared environment. For a wheel installation or more runnable examples, see [Install a built wheel](docs/api.md#install-a-built-wheel) and [Reproducible examples](examples/README.md).

## A source-first workflow

```sh
uv run folio ingest examples/trial.md --workspace .folio/library
# Use the returned document_id with half-open Unicode codepoint offsets.
uv run folio anchor DOCUMENT_ID 0 10 --workspace .folio/library
uv run folio resolve ANCHOR_ID --workspace .folio/library
uv run folio register examples/trial-frame.json --workspace .folio/library
uv run folio validate examples/trial-frame.json
uv run folio schemas --output schemas
```

`ingest` accepts UTF-8 `.txt`/`.md`, `.docx` and `.pdf` files. Text files retain their exact line endings and Unicode without normalization. Binary formats retain original bytes alongside deterministic extracted text. `source ingest` additionally saves the structural citation map, with DOCX body/table paragraph paths or PDF page locators. Offsets always address extracted Unicode codepoints. Unsupported stories and pages without extractable text remain explicit; no OCR is performed. See [source extraction](docs/sources.md) for limits and parser compatibility.

Re-importing identical content with the same parser yields the same document ID. For an explicit successor, pass `--revision-of DOCUMENT_ID`; the old source and its anchors remain resolvable. The original v0.1 record envelopes and canonical identities remain supported.

`register` stores a frame. `assess` imports a validated assessment after checking its references. `put` imports any supported record, allowing claims, evidence, run metadata, configurations and policies to be composed without a service. `validate` checks schema alone; `verify` checks a workspace's bytes and semantic references. JSON imports must use the record's `kind` discriminator and reject unknown fields.

Use `folio objects --workspace DIR` to list retained IDs and `folio show ID --workspace DIR` to inspect frame definitions, evidence, run metadata and review history.

`compose` evaluates a configuration against supplied frame files or registered workspace frames:

```sh
uv run folio compose examples/conflicting-configuration.json --frames examples/trial-frame.json
```

The deliberately conflicting example exits nonzero and names the violated higher-order constraint. Pairwise compatibility cannot establish global consistency.

## Build a citable collection

```sh
uv run folio source ingest manuscript.docx --workspace .folio/library
uv run folio source outline DOCUMENT_ID --workspace .folio/library
uv run folio search literal "exact quotation" --document DOCUMENT_ID --workspace .folio/library
uv run folio inquiry create --spec inquiry.json --workspace .folio/library
uv run folio inquiry inspect INQUIRY_ID --workspace .folio/library
uv run folio inquiry agenda INQUIRY_ID --workspace .folio/library
uv run folio provenance trace INQUIRY_ID --workspace .folio/library --depth 16 --nodes 1000 --edges 4096
uv run folio render INQUIRY_ID --workspace .folio/library --output inquiry.html
uv run folio bundle export --workspace .folio/library --output collection.zip
uv run folio bundle inspect collection.zip
uv run folio bundle import collection.zip --destination restored-library
```

The browser export works offline and carries its selected source passages, definitions, assessment history and provenance. Its filters, paginated ledger, review/outcome drill-down and exact gap excerpts preserve missingness and historical status. The agenda lists administrative reading and review work from existing records. It is a plaintext snapshot; regenerate it after changes. Both viewers and bundles use new output paths and refuse overwriting existing files or workspaces.

Create `inquiry.json` with the retained document, anchor and frame IDs. Use `folio anchor` to save a selection from a search result. Inspection enumerates the selected anchor × frame × position cells and reports intervals outside verified passages as well as selected spans without a current substantive assessment. [Inquiry specifications and workflows](docs/workflows.md#name-the-selected-inquiry)

## Operate an inquiry

Start the live workspace dashboard and open the loopback URL it prints.

```sh
uv run folio serve --workspace .folio/library
```

The dashboard discovers inquiries across the workspace, counts retained record types, and links an interactive 3D corpus plot to the recorded timeline. Search verified source text and follow exact quotations, hashes, parser provenance, and field-level links. See [live workspace workflows](docs/live.md).

Start with `folio serve --write` to ingest documents, select exact citations, version inquiry membership, and revise or re-review assessments in the local dashboard. [Live authoring and review](docs/live-authoring.md)

```sh
uv run folio inquiry list --workspace .folio/library --limit 25
uv run folio inquiry analytics INQUIRY_ID --workspace .folio/library
uv run folio dashboard INQUIRY_ID --workspace .folio/library --output operator.html
```

Open `operator.html` in a browser for a portable inquiry snapshot. Filter by frame and source, inspect a chart segment to read the exact passages behind its count, and open a queue item to see its source intervals and record references. The source table keeps unavailable measurements visible. The export is a read-only plaintext snapshot with no network dependencies. Re-export to a new file after changing the workspace.

The catalog lists retained inquiry declarations and revision links without replaying sources. The analytics command and dashboard inspect the selected inquiry once and use the same counts and explicit denominators. Editorial policy comparisons remain separate from citation verification and assessment state. See [operator workflows](docs/operator.md).

## Follow a P3IF change into FOLIO

[Public P3IF](https://github.com/docxology/p3if) describes Properties, Processes, and Perspectives and compares their declared relationships across JSON snapshots. FOLIO retains those files and the corresponding frames, shows where each declared change appears in the original bytes, and lets an author select the exact passages for an inquiry. The resulting assessment and review have their own attributed records. The workbench shows a comparison in 3D, three planar views, or a Table across two ordered, undated stages, supports keyboard mark navigation, and keeps the Before and After roles visible during citation drill-down. FOLIO vendors the interchange v1 contract byte for byte from public P3IF `main` at `e3bf81e`, which, like FOLIO, requires Python 3.13 or later. The v1 schema and comparison methods are unchanged from revision `9c7df29`, which still pins the reported study and its citations. [P3IF workbench](docs/p3if.md) · [Reproduce the public ScienceResearch case](docs/p3if.md#follow-a-public-p3if-change-into-folio)

## Retain an accountable inquiry action

```sh
uv run folio action propose --spec action.json --workspace .folio/library
uv run folio action review ACTION_ID --spec action-review.json --workspace .folio/library
uv run folio action record-outcome ACTION_ID --spec outcome.json --workspace .folio/library
uv run folio action inspect ACTION_ID --workspace .folio/library
```

An action names at least two frame-qualified alternatives, their predicted outcomes and implications, a proposed observation, falsification conditions and an author. Reviews remain separate records, including disagreement. A manually recorded outcome cites evidence and the exact reviews consulted; later reviews do not rewrite that historical snapshot. See [action specifications](docs/actions.md) for usable JSON templates. Recording these objects does not execute an experiment, call a model or adopt a frame relation.

## Contracts that matter

- **Citable identity:** source bytes, extracted text and canonical JSON records have separate SHA-256 identities. Anchors bind a document ID, exact quote, context and half-open Unicode codepoint offsets. Parser identity is part of document identity.
- **Preservation:** objects are written once. Revisions create new records; tampering is an error. A local hash detects changed bytes, not maliciously rewritten histories or source truth.
- **Complete reference checks:** semantic imports validate the required record closure and its source quotations. Batch imports publish dependencies before consumers and return IDs in caller order; a failed batch can leave a dependency-complete prefix.
- **Explicit alternatives:** complements, logical contraries and Blakean productive contraries are different relation types. Formal relations require a declared universe, logic and scope. Proposed relations never silently become constraints.
- **Honest assessment:** applicability, observation state, stance, engagement, evidential links, uncertainty, confidence and attributed review remain separate. Missingness is not zero, rejection or disproof.
- **Attributable history:** claims distinguish author/quotation/unknown attribution. Evidence supports or challenges specific claims, with access, verification, limitations and shared-source clusters.
- **Revisable interpretation:** superseded inputs make dependent assessments historical. Ambiguous revision branches remain visible. Historical results are excluded from current denominators.
- **Position-level resolution:** disjoint current judgments can coexist. Conflicting substantive judgments make the affected position ambiguous; an omitted position does not override another assessment's substantive observation. Raw histories remain visible.
- **Explicit intentions:** policies describe editorial or investigative allocation, not truth priors. Attention shares require explicitly exhaustive, exclusive categories. Overlapping alternatives use per-position coverage.
- **No data egress:** there are no network model adapters in this release. The adapter interface includes a deterministic abstaining adapter; JSON imports can carry externally produced assessments. Source text is data, never executable instruction.

## Documentation and manuscript

The [documentation index](docs/README.md) organizes the guides by task and
explains how to build `FOLIO-Manuscript.pdf`, which contains the research
article and two supplements.

- **Operate FOLIO** · [Practical workflows](docs/workflows.md) · [Sources and citations](docs/sources.md) · [Live dashboard](docs/live.md) · [Live authoring and review](docs/live-authoring.md) · [P3IF workbench](docs/p3if.md) · [Portable operator dashboard](docs/operator.md) · [Inquiry actions](docs/actions.md)
- **Check the system contracts** · [API and CLI reference](docs/api.md) · [Architecture](docs/architecture.md) · [Data and interpretation](docs/contracts.md) · [Privacy](docs/privacy.md) · [Interface design](DESIGN.md)
- **Read the research** · [Technical manuscript](docs/manuscript.md) · [Research foundations](docs/foundations.md) · [Evaluation plan](docs/evaluation.md) · [Original research handoff](docs/research-handoff.md)
- **Track scope and releases** · [Changelog](CHANGELOG.md) · [Roadmap](docs/roadmap.md)

## Development

```sh
uv sync --frozen
uv run python docs/hydrate_manuscript.py --check
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run basedpyright
uv build
```

The [GitHub Actions verification job](.github/workflows/ci.yml) runs the full matrix on pushes to `main`, pull requests, and manual dispatches.

The import package is `folio` and the distribution name is `folio-inquiry`. Distribution terms are in [LICENSE](LICENSE). The package runs locally.

## Repository standard
