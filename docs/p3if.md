# Compare P3IF snapshots and cite their changes

P3IF stands for **Properties, Processes, and Perspectives Inter-Framework**. A framework is a set of declarations about what matters in a domain, what happens there, and whose viewpoint shapes the reading. P3IF gives those declarations stable IDs and lets a producer name relationships between particular entries. Its public interchange v1 format carries a snapshot of that declared graph as JSON. [Public P3IF project](https://github.com/docxology/p3if) · [Interchange v1](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/docs/interchange.md)

FOLIO is a local consumer. It verifies a snapshot against the public P3IF contract, retains the original JSON, and makes the declarations available in a scoped inquiry. Operators can replay the exact JSON values, keep selected quotations, and record how an interpretation was assessed, revised, and reviewed. A person can reproduce the public graph comparison with the two original files. Reproducing a particular local inquiry also requires its retained selection and review records. [Reading the cube](frontmatter/p3if-cube.md)

## What a P3IF snapshot describes

The public [Synthetic archive intake snapshot](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/examples/interchange/framework-v1.json) offers a small example.

| Declaration | Question it answers | Example in the public snapshot |
| --- | --- | --- |
| Property | What characteristic is being described? | **Source fidelity** names whether retained input matches bytes received at intake. |
| Process | What activity is being described? | **Verify intake** declares inputs, an output, and a step to compare a digest. |
| Perspective | Whose viewpoint and concerns are represented? | **Archive operator** names a viewpoint concerned with traceability. |
| Relationship | Which declared entries belong together here? | `relationship.fidelity-at-intake` connects those three IDs and explicitly declares strength zero. |

The same snapshot connects **Retention window** to the **Archive operator**, filling one of two possible Property–Perspective pair coordinates. The fidelity-at-intake relationship fills one of two possible triple coordinates. The pair omits strength, while the triple explicitly records zero. A process declaration carries data about an activity. A relationship records the producer's association. An operator still has to check the intake bytes and attribute a finding to evidence. [P3IF coverage definitions](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/docs/manuscript/METHODS.md)

## What FOLIO adds

Use [the published schema](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/schemas/p3if-interchange-v1.schema.json) to implement a producer and the public validation command to verify a generated snapshot. Use [the FOLIO record contracts](contracts.md#p3if-exact-citations) when interpreting import IDs, anchor records, or review state.

| Task | Public P3IF contract and tools | FOLIO workspace |
| --- | --- | --- |
| Exchange a framework | The producer supplies a v1 JSON snapshot. The schema describes the wire fields. The public validator also checks cross-collection IDs and typed endpoints. | Preview applies the pinned public validator and local limits. Import binds the original bytes, structural record, canonical graph digest, and projected frames. |
| Describe or compare declarations | Analysis counts sparse pair and triple coordinates. Compare and transition use stable IDs in two snapshots with the same framework ID. | The workbench browses verified retained imports, shows the selected version roles, and binds the public results to both local import IDs. |
| Cite a declaration | The stable ID identifies a declaration within the public graph. The raw file contains its concrete spelling and position. | Source replay finds the exact JSON Pointer, codepoint and byte intervals, and full quotation hash in the retained original. An operator can save the present quotation as a native anchor. |
| Interpret selected evidence | The interchange preserves the producer's declarations and supplied evidence references. | A scoped inquiry selects source documents, anchors, and frames. Attributable assessments and reviews record how a person interpreted and revised the evidence. |

![Read left to right from the P3IF graph to a FOLIO inquiry. Stable IDs identify declarations and relationship endpoints. Source replay binds a JSON Pointer, a half-open span, and a quotation hash to the original JSON. The inquiry selects sources, anchors, and frames for an attributed assessment and review.](figures/p3if-folio-boundary.png)

FOLIO can export the retained interchange for another consumer. Its local inquiry, assessment, and review history stays in the workspace.

## Follow a public P3IF change into FOLIO

The public ScienceResearch case **A04** gives the two layers a common task. P3IF reports a property removal, a property addition with the same display name, and a relationship that keeps its ID while changing its Property endpoint. FOLIO replays each declaration in the original bytes of the matching snapshot. The same relationship has two different JSON Pointers because its array position also changed. [Bundled A04 fixture expectations](../tests/fixtures/p3if-public/case-manifest.json)

| A04 declaration | Before source | After source |
| --- | --- | --- |
| Rewired relationship | `/relationships/42` | `/relationships/28` |
| Removed property ID | `/properties/15` | Verified absence |
| Added property ID | Verified absence | `/properties/0` |

The two present relationship quotations can become native anchors selected in an inquiry. The case distinguishes the deltas in declared IDs and endpoints, their exact textual locations, and the operator's decision to retain them for review. P3IF supplies the declarations, their stable IDs, and the ordinal stage of each snapshot. FOLIO adds exact bytes, codepoint anchors, the inquiry, the assessment, the review, and UTC recorded times for the review and its run. The [teaching thread](manuscript.md#an-evidence-chain-shared-by-both-cases) follows A04 beside the worked inquiry through the same five steps.

From the FOLIO checkout, run the handoff with the two bundled snapshots. The script checks the source digests before it creates the inquiry. [Executable handoff](../examples/p3if_handoff.py)

```sh
vectors=tests/fixtures/p3if-public
uv run --frozen python examples/p3if_handoff.py \
  "$vectors/A04/before.json" "$vectors/A04/after.json"
```

The example checks the original file digests, replays all three transition events, and verifies the codepoint and byte slices of each present declaration. Its JSON receipt includes the source citations, comparative inquiry audit, approved wording, and workspace verification result. It uses simulated review roles. Add `--workspace NEW_PATH` to retain the demonstration records for inspection. See [the manual replay](#replay-the-bundled-a04-pair) to reproduce the comparison and source-proof portions by hand.

## Import and use a framework

1. Open **P3IF workbench** in a write-enabled FOLIO dashboard. Select a local version 1 interchange file and choose **Preview framework**. The preview validates the graph without adding workspace objects.
2. Check the counts, source SHA-256, and semantic SHA-256. Choose **Retain framework** to save the original bytes, their exact UTF-8 representation, and the projected frame records.
3. Browse **Properties**, **Processes**, **Perspectives**, and **Relationships**. Relations display only the endpoints and scores declared by the source. Expand an entry to inspect its exact identifiers and supplied fields.
4. Choose **Use frames in inquiry** to include the retained source and projected frames in the existing inquiry composer. Select exact passages, enter a scope and rationale, and submit the inquiry when ready. Ordinary FOLIO assessment and review then apply.

The workbench can browse retained imports in read-only mode. File reads and all workspace operations stay local. For an older P3IF export, use the public project's migration command to produce the versioned interchange first.

## Analyze coverage and compare versions

Use **Analysis** for linked and unlinked axis entries, declared pair and triple coverage, and reported, missing, or zero scores. Coverage divides distinct declared coordinates by the product of axis sizes in the matching pair or triple space. Several relationship records can occupy the same coordinate. The report separates omitted values, explicit nulls, and declared zeros. Interpret any uncovered coordinate in the inquiry's scope before treating it as a research gap.

Open **Compare** to choose another retained import with the same declared public framework ID. FOLIO replays both exact sources before invoking the public stable-ID comparison. The result distinguishes added and removed IDs, field changes, and relationship rewiring. Different file encodings of the same canonical graph can have distinct import IDs and an empty semantic delta. [Public P3IF methods](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/docs/manuscript/METHODS.md)

## Explore a transition and cite a change

1. Retain two snapshots with the same framework ID. Open the earlier one, choose **Compare**, select the later one, then run the comparison. The earlier and later roles come from this selection.
2. Choose a view. **3D** shows the fixed Property, Process, and Perspective axes together. **Properties × Processes**, **Properties × Perspectives**, and **Processes × Perspectives** project the changes onto one pair of axes, and **Table** lists the changes on the current page as rows. Each axis keeps one rank per stable ID in stable-ID order across both snapshots, so rank position and distance between marks carry no measured meaning. A relationship with no endpoint on a displayed axis sits on an **Unspecified base plane** in 3D or an **Unspecified base line** in a planar view.

   Use **Snapshot stage (ordered, not dated)**, the Before and After controls, or playback to switch stages. Stage 1 is **Before (baseline)** and stage 2 is **After (comparison)**, in the order you selected them. The interchange requires no acquisition timestamp for either snapshot and supplies no intermediate states, so the stage has order only. A producer may still date individual declarations. FOLIO's own runs, reviews, actions, and outcomes carry UTC times on the workspace **Recorded time** strip.

   To work from the keyboard, use **Previous mark** and **Next mark**, which report *Mark N of M* with the event label, or Tab to a mark and press Enter or Space. With the 3D region focused, the arrow keys rotate, plus or minus zooms, and zero resets the camera. **Reduce motion** starts from the system preference and switches stages without animation.
3. Select a change from the plot or the change list. Choose **Show exact change provenance** to view each retained import, its exact JSON Pointer, half-open Unicode codepoint and UTF-8 byte offsets, and the SHA-256 of the complete original quotation. The card also shows source and text SHA-256 values and the parser identity. The preview can be shorter than the original JSON object. The offsets and quotation hash still cover the complete original object. If the object exists on one side only, the replay reports its absence on the other side. Follow any citation into the record inspector: its **Comparison snapshot roles** panel keeps **Before (baseline)** and **After (comparison)** listed, marks the one you are viewing, and labels a record common to both as **Before & After (shared source)**. Both roles stay listed while you drill down or go Back. A side with no declaration reads *Verified absence: this snapshot declares no entry with this kind and stable ID.*
4. In authoring mode, choose **Retain exact change anchors**. FOLIO verifies both snapshots again and retains native exact anchors. Then choose **Add change evidence to inquiry draft**. The inquiry composer receives the two source documents, the retained anchors, and the relevant projected frames. Supply or edit the question, scope, and rationale, then use the ordinary **Create inquiry** action. Evidence preparation and inquiry submission are separate steps. The resulting citations can be replayed through the existing provenance inspector and used in assessment and review.

The workbench uses the same sparse transition projection as the public CLI. A relationship with two declared axes appears on the remaining axis's base plane. An axis-member change occupies its own axis slot and uses the base-plane positions on the other two axes. Framework-level metadata changes appear in the change list and have no declared coordinate. For a pair with zero change events, inspect an unchanged declaration with the standalone source citation CLI described below. [Public transition methods](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/docs/interchange.md#project-changes-across-two-stages)

## Audit a comparative inquiry

Open a retained inquiry and select **Audit P3IF evidence**. The audit uses a saved comparison reference to locate the two imports and the declared event. It replays both original sources, resolves the exact event and compares the replayed objects to the inquiry's immutable anchor selections. It also checks matching current assessments and their citation records. Follow the anchor and assessment links to inspect the retained quotation, its parser, and any attributed review decision.

An inquiry with no saved comparison reference has no comparative evidence audit. A reference copied into prose does not make a source verified. The audit shows missing or unavailable evidence explicitly, and its source fidelity verdict is separate from the assessor's stance, the attributed review decision, and any claim about research usefulness.

Use the public audit to compare exact interchange files and reproduce the case independently. FOLIO's private audit adds selected anchors, assessment runs, citation records, and attributed reviews to the verification. [Public P3IF methods](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/docs/manuscript/METHODS.md) · [Public ScienceResearch worked case](https://github.com/docxology/p3if/blob/9c7df292e68c8593c9ac7595936fa6afbeff7c89/docs/manuscript/scienceresearch-audit.md)

## Import, inspect, and replay from the command line

Run commands from the FOLIO checkout. Replace each uppercase argument with the named identity from a preceding receipt. `IMPORT_ID` is the P3IF import's content address, which is distinct from its public framework ID, Document ID, and source SHA-256.

```sh
uv run folio p3if preview framework.p3if.json
uv run folio p3if import framework.p3if.json --workspace .folio/library
uv run folio p3if list --workspace .folio/library
uv run folio p3if inspect IMPORT_ID --axis perspective \
  --workspace .folio/library
uv run folio p3if inspect IMPORT_ID --axis relationship --query dependency \
  --workspace .folio/library
uv run folio p3if analyze IMPORT_ID --workspace .folio/library
uv run folio p3if compare BEFORE_IMPORT AFTER_IMPORT --workspace .folio/library
uv run folio p3if transition BEFORE_IMPORT AFTER_IMPORT \
  --workspace .folio/library
uv run folio p3if audit BEFORE_IMPORT AFTER_IMPORT --workspace .folio/library
uv run folio p3if audit-inquiry INQUIRY_ID --workspace .folio/library
uv run folio p3if export IMPORT_ID --workspace .folio/library | p3if analyze -
uv run folio p3if compose IMPORT_ID RELATIONSHIP_ID \
  --workspace .folio/library > configuration.json
uv run folio compose configuration.json --workspace .folio/library
uv run folio provenance trace IMPORT_ID --workspace .folio/library
uv run folio verify --workspace .folio/library
```

Every line above invokes FOLIO's own `folio p3if` subcommands except the right-hand side of the export pipeline. That `p3if analyze -` is the public P3IF command line, a separate program that must be installed in the shell's own environment; `uv run folio` does not provide it. The block changes the workspace only at `p3if import`. All other lines read retained records, and `compose` writes its draft to the file you redirect it to.

To page transition events, start with `p3if transition BEFORE_IMPORT AFTER_IMPORT --offset 0` and pass each returned `next_offset` until it is null. Each page carries up to 256 events and includes the complete categorical axes for the pair. Omit `--offset` for a single receipt with all events.

The compose command emits a native configuration draft from a single declared relationship. A pair selects two exact positions, and a triad selects three. To retain the evaluated configuration, use the ordinary `folio put` command.

`folio p3if export` writes verified interchange bytes to stdout for local reuse. Add `--canonical` to request the public canonical encoding. Both modes export the retained P3IF graph. The FOLIO assessment and review records stay in the workspace.

## Verify citations from a retained snapshot

Choose the receipt that answers your question. All four commands replay the required original sources. Only explicit `--retain` writes native anchors.

| Question | Command and result |
| --- | --- |
| What exact source object supports this change? | `p3if change-evidence BEFORE AFTER KIND EVENT_ID` returns proof and a bounded quotation preview for each present side. It requires a genuine transition event. |
| Which exact quotations support a page of changes? | `p3if change-evidence-page BEFORE AFTER` returns full change-evidence receipts in transition order. |
| How can an independent reader check all changed objects? | `p3if change-citations BEFORE AFTER` returns the two source SHA-256s and a compact pointer, offset, and quotation-hash proof for each present side. |
| Can I cite a declaration even if it did not change? | `p3if source-citation IMPORT KIND STABLE_ID` returns a compact proof for an individual verified snapshot, including a declaration on an identical-byte or encoding-only control. |

For both paged commands, the default and maximum page size is 16. Pass the returned `next_offset` to `--offset` until it is null. A verified comparison with zero events still reports its exact source identities. A null span indicates verified absence of that exact kind and stable ID. Missing or mismatched source material fails replay instead of producing an absence claim.

### Replay the bundled A04 pair

Use the bundled snapshots and their fixture manifest. The script stores each import ID in its matching baseline or comparison variable. The two imports write to a new workspace. The remaining commands read it and write the proof to the temporary directory.

```sh
vectors=tests/fixtures/p3if-public
proof_run=$(cd "$(mktemp -d)" && pwd -P)
workspace="$proof_run/workspace"
read_import_id() {
  uv run --frozen python -c 'import json, sys; print(json.load(sys.stdin)["import_id"])'
}
BEFORE=$(uv run --frozen folio p3if import "$vectors/A04/before.json" \
  --workspace "$workspace" | read_import_id)
AFTER=$(uv run --frozen folio p3if import "$vectors/A04/after.json" \
  --workspace "$workspace" | read_import_id)
EVENT=9facc6b7-ad5f-4138-968f-d3ccc87c74f7
uv run --frozen folio p3if change-evidence "$BEFORE" "$AFTER" relationship "$EVENT" \
  --workspace "$workspace"
uv run --frozen folio p3if change-citations "$BEFORE" "$AFTER" --workspace "$workspace"
uv run --frozen folio p3if source-citation "$BEFORE" relationship "$EVENT" \
  --workspace "$workspace" > "$proof_run/a04-before-proof.json"
```

For a present side, compare the source hash, JSON Pointer, half-open codepoint offsets (`start`, `end`), UTF-8 byte offsets (`start_byte`, `end_byte`), and full `quote_sha256` to the fixture manifest. Compute the quotation hash from the original byte slice. Whole-object hashes remain verifiable when a displayed quotation preview is truncated. A stable declaration can move to a different pointer when an array is reordered. Property and relationship pointers refer to their respective `/properties/N` and `/relationships/N` arrays, so the pointer's second token is an array index. IDs that contain `/` or `~` stay in the declaration values. If a pointer names a JSON object key with those characters, the key token uses `~1` and `~0`, respectively. [JSON Pointer, RFC 6901 sections 3–4](https://www.rfc-editor.org/rfc/rfc6901.html) · [Fixture manifest](../tests/fixtures/p3if-public/case-manifest.json)

#### Check a proof against the external key

A self-consistent proof can still name the wrong source or a different occurrence of the same text. The standalone checker uses the original snapshot and the expected fixture result as references independent of the proof. Run it from the same shell. [Standalone proof checker](../examples/verify_p3if_citation.py)

```sh
uv run --frozen python examples/verify_p3if_citation.py \
  --manifest "$vectors/case-manifest.json" \
  --source "$vectors/A04/before.json" \
  --case A04 --kind relationship --id "$EVENT" --side before \
  --proof "$proof_run/a04-before-proof.json"
```

For a present side the checker requires all of the following, and names the first disagreement on standard error with exit status 1.

| Check | What it rules out |
| --- | --- |
| Source SHA-256 equals the manifest's digest for that role, and the key row names the same source | The right quotation replayed against the wrong snapshot |
| `0 <= start < end <= len(text)`, and both byte offsets equal the UTF-8 lengths of the decoded prefixes `text[:start]` and `text[:end]` | A byte interval that merely happens to hold equal bytes |
| SHA-256 of the byte slice equals the key's `quote_sha256` | A changed or truncated quotation |
| The pointer is `/framework` for framework identity or `/COLLECTION/N` for an array declaration, and the addressed object occupies exactly `[start, end)` | An identical value at a different position in the file |
| The quoted declaration's `id` is the requested stable ID | A neighbouring declaration |
| With `--proof`, a JSON object with unique members and integer offsets supplies the same source, kind, ID and whole span as the key | A self-consistent proof of something else or an ambiguous proof |

Check the removed property's absent side the same way. The key row is `null` for that role, so the checker verifies the After digest, reads the complete `properties` array, and requires that no element declares the ID. An absence is bound to one validated snapshot, one declaration kind and one stable ID.

```sh
uv run --frozen folio p3if source-citation "$AFTER" property \
  43bbdf6b-9e6e-49d1-b39b-8afdc108a5ec \
  --workspace "$workspace" > "$proof_run/a04-after-absence.json"
uv run --frozen python examples/verify_p3if_citation.py \
  --manifest "$vectors/case-manifest.json" \
  --source "$vectors/A04/after.json" \
  --case A04 --kind property --id 43bbdf6b-9e6e-49d1-b39b-8afdc108a5ec \
  --side after --proof "$proof_run/a04-after-absence.json"
```

These checks verify one side at a time. Their errors behave the same under `python -O`. `tests/test_example_citation_check.py` runs every A04 side against the bundled public fixtures and checks that altered key rows and malformed proof files are refused.

Add `--retain` to `change-evidence` to preserve the present quotations as native anchors. Trace their IDs with `folio provenance trace` or replay the quotation in the provenance inspector. Repeating an exact retain operation reuses existing anchor IDs. A01 and A09 exercise contextual declarations through `source-citation` with empty transition results. [Bundled replay procedure](reproducibility.md#replay-the-public-p3if-cases)

### Relate proofs to review and performance

Exact replay identifies the original text used in a comparison. The measured software benchmarks time FOLIO replay and compare the work of discovery with using a supplied location. The inquiry records the author's choice of evidence, scope and wording, and the reviewer's decision. Those decisions supply a distinct question for an evaluation with human reviewers. [Benchmark methods](evaluation.md#current-benchmark-methods) · [Run the benchmarks](reproducibility.md#run-the-current-benchmarks)

## Identity and projection

An import binds the exact UTF-8 source bytes and their structural record to the canonical graph SHA-256 and its frame outputs. Whitespace or key order changes the source digest when it changes the bytes. The public canonical encoding sorts object keys and the four declaration collections, preserving order in fields such as process steps. Two inputs with the same canonical graph digest share projected frame IDs. Distinct exact sources retain separate import identities, and importing identical bytes again returns the same records.

Each nonempty dimension becomes one overlapping FOLIO frame. Its positions retain the P3IF IDs, labels, supplied descriptions, and domains. A projected position explicitly labels an omitted description. Applicability depends on the inquiry and selected passages. Empty dimensions produce no frame. Relationships and their source-supplied references remain in the retained interchange. Omitted scores, explicit nulls, and numerical zeros keep their declared states. FOLIO constraints, evidence records, and assessments come from separate authored records.

The app accepts local JSON files up to 4 MiB and projects up to 3,000 positions per import, within the existing workspace limits. The graph parser applies its own bounds for records and nesting. Browsing replays the retained source and checks that its projection still matches the immutable records. The catalog shows retained metadata even if later replay becomes unavailable.

FOLIO ships byte-identical copies of the public wire contract, schema, sparse analysis, audit, and transition implementation from public P3IF `main` at [`e3bf81e`](https://github.com/docxology/p3if/commit/e3bf81edd60439a227d04a84f2505c31ca6138e7). It can run these methods offline without the P3IF visualization or web runtime. The browser links to the public docs for the definition of each metric and the command-line equivalent. That P3IF revision requires Python 3.13 or later, the same floor as FOLIO. `tests/test_p3if_public_parity.py` pins the Git blob of every vendored file and, when a public P3IF checkout is present, compares each one byte for byte. Compared with the pinned [results revision](https://github.com/docxology/p3if/commit/9c7df292e68c8593c9ac7595936fa6afbeff7c89), the v1 schema and the analysis, audit and transition modules are unchanged and `interchange.py` differs only in Python-version typing syntax, so snapshots keep the same wire contract and study citations stay bound to `9c7df29`. Future upgrades require a deliberate dependency update and compatibility tests.
