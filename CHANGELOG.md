# Changelog

## Unreleased

## [2026.12.30] (planned)

- Pin pypdf 7.2.0 for new PDF records. Preserve the parser identities of existing
  records and require the original environment to replay 7.0.0 extractions.

- Use a calendar version for development while keeping the software release and paper citation distinct.
- Separate the repository summary from the full print edition so the summary can be read in PDF and HTML.

- Point CodeMeta readers to FOLIO's proprietary license and check it against the package and citation metadata.

- Regroup the article and technical supplements around evidence, worked inquiries, evaluation, and reproduction. Restyle the figures in black, white, and red, and condense the cover byline with a Zenodo DOI status.

- Redesign the cover, add standalone graphical abstracts on P3IF, inquiry revision, and evaluation before the contents, and restore red PDF hyperlinks. Refine the article's section titles, evidence comparisons, and scholarly references.

- Limit inquiry report work to selected memberships while retaining workspace-wide revision status. Index policy and position summaries, and apply the same evidence eligibility to passage counts and witness lists.
- Enforce replay deadlines around extraction. Flush bundle staging before publication and preserve the published-path diagnostic if archive cleanup fails.
- Preserve backward exact-search navigation across continuation windows, queue workspace refresh after writes, and keep P3IF draft actions available when a change is reselected during retention.
- Match the P3IF wire rules for framework IDs and reject ambiguous JSON or fractional values in standalone citation proofs.
- Tighten the article around its evidence and move key figures nearer their first discussion. Wrap printed DOIs, clarify the reproduction procedures, and check PDF navigation and revision links before publication.

- Verify retained inputs across literal searches, replay saved anchors before returning them, and reject a source file that changes while it is being read. Live search continues from an exact codepoint after the hit-offset limit.
- Count passage-level witnesses only from the current observed judgment and preserve ambiguous or conflicting passage states. Scope source replay to the selected inquiry and require citation eligibility for review-based editorial exclusions.
- Serialize related action and outcome publication. Report the published path if an archive or offline HTML export succeeds before parent-directory synchronization fails.
- Check P3IF record capacity before import, locate a page of change citations in a shared scan per snapshot, and add bounded paging to `folio p3if transition` through `--offset`.
- Add the frozen A13 fixtures to the offline P3IF replay tests. The revised manuscript distinguishes the reproducible local replay, the historical workspace check, and the model study. The PDF build checks the hydrated article and binds local figures and repository links to the source revision.
- Document Linux and macOS platform requirements, installation, the Python API, and replayable CLI examples.

- Place each manuscript figure directly after the paragraph that introduces it, so a figure no longer floats to a page of its own between two halves of a sentence.

- Add a per-passage counting mode. Each inquiry cell carries a `passage_status`, and `passage_coverage` counts, for each position, the selected passages that carry the observation: judged observed on their own words, or cited by another target's current observed judgment. A target observed only through another passage reads `via_witness`. Target-based rows are unchanged.
- Generate `docs/manuscript.md` from `docs/manuscript.src.md` and `docs/manuscript-facts.json`. Every quantity is a token with a ledger value, kind and source, and `docs/hydrate_manuscript.py --check` fails on a typed number in the prose.

- Retitle the manuscript, give article sections and supplement chapters descriptive headings, and include both levels in the linked contents. Move runnable procedures and artifact checks into the reproduction chapter. Redraw the figures and revise their captions for print.

- Mark witness passages. An inquiry cell's `witness_for` lists the selected targets whose current judgment cites its anchor, the coverage row names selected witnesses, and the offline viewer and both dashboards show the mark. The cell's status is unchanged.
- Add `docs/manuscript-facts.json`, a ledger of manuscript values recorded from an external or held source, and tests that recompute every printed value the repository holds.

- Label projected assessments in inquiry inspection. Each cell names its current assessment and gives every displayed assessment a scope: the authoring inquiry, `authored_here`, `projected` or `origin_unknown`, and any witness passage outside the viewed selection. A new `coverage` row keeps each position's numerator, denominator, contributing anchors and exclusion counts together. These are derived views, and the registry stays at 19 kinds. The offline viewer shows the labels.
- Add `examples/verify_p3if_citation.py`, a standard-library check of one P3IF citation side against the frozen external key, including verified absences, with tests over the public A04 fixture and tampered key rows.
- Print both inquiry views after the approval in the worked example, and test it as a subprocess.
- Revise the manuscript in response to an external review dated 24 November 2026: define the unit of an observation, credit the 2023 P3IF proposal, correct the snapshot-time, cache-equivalence and A04 identity statements, restate the evidence as five questions, add a precedent comparison, a reproducibility table and registry-resolved references, and add the scope-projection figure. A test recomputes every printed ablation statistic from the bundled case data.
- Pin every repository link in the printed manuscript to the commit it was built from. The front matter keeps one graphical abstract, and the three overview plates move to the Technical Reference.
- Add `CITATION.cff`.
- Show the projection labels in the live dashboard and the operator dashboard through three derived `OperatorAnalytics` cell fields.
- Name the symbolic-link refusal in the storage error, and resolve documented temporary directories to their physical paths.
- Test a PDF page whose text-layer order puts a qualification before the sentence it limits, and document the case.
- Add a release compatibility table to the roadmap.

- Add a generated four-layer architecture overview (`docs/figures/folio-architecture-overview.svg`) to the README. Its renderer checks the 19 record kinds against the registry and rejects text collisions.
- Record the registry at 19 kinds with the additive `p3if_import` boundary. FOLIO requires Python 3.13 or later.
- Vendor `interchange.py` byte for byte from public P3IF `main` at `e3bf81e`, which also requires Python 3.13 or later. The compatibility module `p3if_interchange` only re-exports it. A parity test pins every vendored file's Git blob and compares it with a public P3IF checkout when one is present. Study citations stay pinned to `9c7df29`.
- Regenerate the four record schemas whose definitions now reach `P3IFImport`; `folio schemas` reproduces every committed schema exactly, and schema export replaces each file atomically.
- Harden the loopback dashboard: strict UTF-8 JSON admission without duplicate keys or non-finite numbers, a generic `500` for unexpected faults, quiet client disconnects, refused SVG event, link and style attributes, and inert embedded data. The inspector keeps its original opener, and the P3IF workbench announces the shown view and stage.
- Run CI on Python 3.13, 3.14 and 3.15. While the repository is private, automatic runs skip and `workflow_dispatch` runs the full matrix.

- Document the P3IF interchange workbench and exact source-citation replay. Expand the manuscript’s related work, evidence and methods, and add six reproducible vector figures. Render the manuscript with pinned `docxology/template`, including the Operator Guide and Technical Reference as supplements in the same PDF.

- Enable opt-in local dashboard authoring for document ingestion, exact Unicode anchors, and new inquiry declarations.
- Retain evidence-backed assessments and attributable review decisions with exact citation replay.
- Add inquiry successors for newly selected passages and assessment successors for changes-requested decisions. Re-review the new assessment while preserving every predecessor and decision.
- Document the end-to-end workflow, local HTTP contract, and design and evaluation rationale in a technical manuscript.

- Preserve multiline search queries, show unavailable source reasons, and retain visualization controls across workspace windows.
- Render exact canonical record JSON and open verified passages beyond 8 MiB codepoints when the retained source fits the live replay budget.

- Serve a workspace dashboard on loopback with read-only defaults, inquiry discovery, corpus analytics, exact text search, and field-level provenance navigation.
- Explore retained documents in 3D and planar views, scrub recorded events, and follow explicit document revisions independently of calendar time.

- Add an offline operator dashboard with assessment state charts, scoped review items, exact source inspection and editorial comparisons.
- Add bounded inquiry discovery and machine-readable operator analytics.
- Index inquiry references and source-gap coverage to avoid repeated scans while preserving exact output.

## 0.3.0 — 2026-11-06

- Added `inquiry_action`, `inquiry_action_review` and `inquiry_action_outcome`: manual proposals with frame-qualified alternatives, independent retained decisions and evidence-linked observations with exact consulted-review snapshots.
- Added `action propose`, `action review`, `action record-outcome`, `action inspect`, `inquiry agenda` and bounded `provenance trace` CLI services.
- Added administrative reading/review agendas, a paginated offline action/operation/reanchor ledger, independent review/outcome histories, labeled provenance and exact source-gap excerpts.
- Strengthened semantic imports and workspace verification to validate complete required reference closures. Batch publications write dependencies first, preserve caller-order return IDs and can retain a dependency-complete prefix after I/O failure.
- Resolved parallel judgments per anchor/frame/position, preserving useful disjoint observations and explicit substantive conflicts without turning omitted entries into judgments.
- Added finite operation-owned successful-extraction and ancestry reuse with final used-file identity/version/hash revalidation.
- Added DOCX policy2 admission bounds for individual XML namespace/expanded names, package-wide XML metadata and emitted structural metadata. Safe current-backend policy1 replay preserves its original representation; unsafe old input fails explicitly.
- Corrected bundle import errors after successful rename: a parent-directory synchronization failure identifies the published workspace and unverified durability instead of claiming retained staging.
- Rejects non-hash object identifiers before opening paths. Record batches and source revisions finish their source rechecks before publishing bytes. Workspace reports use the same graph they verified.
- Verifies action reviews and outcomes before treating them as current authority. Unverified history remains available with explicit reasons.
- Admits bounded record counts and byte sizes before trace and inquiry reads. Trace leaves blob contents unchecked; inquiry verifies the source and text it uses under a separate replay budget.

Compatibility: the previous 15 persisted kinds retain fields, defaults, canonical IDs and `schema_version: "0.1"`; the registry now has 18 kinds. Bundle format stays `0.2`. Retained UTF-8 version 1 replay remains uncapped. No model adapter, experiment execution, ontology promotion or scientific efficacy claim is introduced.

## 0.2.0

Added structured DOCX/PDF sources, deterministic citation maps, exact literal search, explicit reviewed reanchoring, bounded inquiries, accountable frame operations, configuration comparison, verified workspace bundles and a self-contained offline viewer. Existing record envelopes remained at `0.1`.
