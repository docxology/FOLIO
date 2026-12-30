# Python API and CLI reference

Use the Python library for typed in-process calls, the CLI for local automation, and the loopback HTTP routes for the packaged dashboard. All three use the same retained identities and enforce their own operation bounds.

## Install a built wheel

From a checkout, build and install the wheel into a separate environment on Linux or macOS. The distribution is `folio-inquiry`, the Python import is `folio`, and the executable is `folio`.

```sh
uv build --wheel
uv venv --python 3.13 .folio/installed
uv pip install --python .folio/installed/bin/python dist/folio_inquiry-2026.12.30-py3-none-any.whl
.folio/installed/bin/folio demo --workspace .folio/installed-demo
.folio/installed/bin/folio verify --workspace .folio/installed-demo
```

The installed demo includes its synthetic source. To run examples that refer to files under `examples/` or `tests/fixtures/`, use the checkout. The workspace path must use physical directory names. Shell users can use `pwd -P` to obtain the physical path to the current directory. DOCX replay also depends on the recorded Expat version, and bundle import needs the platform's exclusive rename operation on the destination filesystem. [Source parser requirements](sources.md#extraction-policies) · [Workspace transport](workflows.md#transport-the-complete-retained-workspace)

## Python interfaces and integrity

This example works with the installed package. It writes a synthetic UTF-8 file, selects the half-open codepoint span `[2, 3)`, and resolves the exact character.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from folio.records import verify_workspace
from folio.source import ingest, make_anchor, resolve_anchor
from folio.storage import Store

with TemporaryDirectory() as directory:
    root = Path(directory).resolve()
    source = root / "note.txt"
    source.write_bytes("A é.\r\n".encode("utf-8"))
    store = Store(root / "workspace")
    document_id, _ = ingest(source, store)
    anchor_id, _ = make_anchor(store, document_id, 2, 3)
    assert resolve_anchor(store, anchor_id) == "é"
    assert verify_workspace(store) == ()
```

Use `folio.records.put_record(record, store)` for semantic imports. It parses the candidate and validates its complete required reference closure, including source quotations, before publishing. `Store.put_record` is the low-level typed object primitive. Its caller is responsible for semantic references. `verify_workspace(store)` returns a tuple of integrity errors, empty on success. `load_records` reads the hash-verified canonical objects. Use `load_verified_records` to obtain the mapping after required semantic and source replay checks. Parse external bytes before building trusted model instances.

Parse files with `parse_record(bytes)` or a specific model's `model_validate_json(bytes, strict=True)`. A run's `input_ids` name its exact direct saved inputs, such as anchor, frame, claim, and evidence IDs. Transitive document dependencies remain reachable through the anchors. Changes create new IDs. For single-record imports, save dependencies before consumers; `put_records` accepts a pending graph in any order. `Run.parameters` and `Policy.targets` use immutable arrays of `{key,value}` and `{position_key,value}` records respectively.

A provenance trace shows declared links. Source replay checks original material and parser output. A complete required closure combines semantic reference validation and the needed source proofs. Python callers can use `folio.source_verification.SourceVerification` and `folio.record_validation.RecordValidation` to share this work within a bounded operation.

## Local command line

The table lists selected commands. `uv run folio --help` and each group's `--help`, such as `uv run folio p3if --help`, enumerate every command; the [P3IF guide](p3if.md#import-inspect-and-replay-from-the-command-line) covers the P3IF subcommands. A request is admitted under per-request limits, and traversal and output are bounded separately, as [typed services and workload bounds](#typed-services-and-workload-bounds) sets out.

| Command | Result | Failure |
|---|---|---|
| `ingest PATH [--revision-of ID] --workspace DIR` | Document ID and parser/source identity | Unsupported format/encoding, invalid predecessor |
| `anchor DOCUMENT_ID START END --workspace DIR` | Exact quotation anchor and ID | Empty, reversed or out-of-range span |
| `resolve ANCHOR_ID --workspace DIR` | Verified exact quotation | Changed bytes, quotation or context |
| `register FRAME.json --workspace DIR` | Validated frame ID | Invalid relation, scope, version or reference |
| `put RECORD.json --workspace DIR` | Validated record ID | Schema, reference, or source violation |
| `assess ASSESSMENT.json --workspace DIR` | Imported attributable assessment ID | Unknown positions, mismatched claims/runs/rubrics |
| `objects --workspace DIR` | All retained record IDs and kinds | Corrupt/noncanonical objects |
| `show ID --workspace DIR` | Original typed record | Unknown identity or corrupt workspace |
| `compose CONFIG.json [--frames FRAME.json] --workspace DIR` | Validity and every explicit violation | Exit 1 for a failed composition |
| `report --workspace DIR` | Cells, missingness, freshness, denominators, policy comparisons | Invalid workspace references or bytes |
| `verify --workspace DIR` | `valid` and integrity errors | Exit 1 for failed integrity |
| `validate RECORD.json` | Schema-validated record | Exit 1; schema validation alone does not resolve references |
| `schemas --output DIR` | Persisted record, union, and operation JSON Schemas | Filesystem error |
| `demo --workspace DIR` | Deterministic worked-example report | Integrity or semantic failure |
| `source ingest PATH [--revision-of ID] --workspace DIR` | Document plus deterministic SourceStructure | Parser, format or workload limit failure |
| `source outline DOCUMENT_ID --workspace DIR` | Replayed structural citation map | Unrecognized backend, invalid source/text |
| `source validate DOCUMENT_ID --workspace DIR` | Verified parser/source receipt | Replay or ancestry failure |
| `search literal QUERY --workspace DIR` | Exact bounded codepoint spans, locators and scan scope. Repeat `--document ID` to restrict scope. Use `--limit N` to bound hits. | Unavailable source or exceeded workload |
| `reanchor propose ANCHOR_ID --target DOCUMENT_ID --workspace DIR` | Retained exact candidates and proposal ID | Invalid source or original anchor |
| `reanchor review PROPOSAL_ID --spec REVIEW.json --workspace DIR` | Independent review and optional new anchor | Missing explicit choice, invalid candidate/replay |
| `inquiry create --spec INQUIRY.json --workspace DIR` | Immutable inquiry ID and explicit universe | Membership, lineage or cell-budget violation |
| `inquiry list --workspace DIR [--limit N] [--offset N]` | Bounded inquiry catalog with predecessor links | Record budget or invalid pagination |
| `inquiry inspect ID --workspace DIR` | Every selected cell, history and source gaps | Exceeded finite inspection budgets |
| `inquiry analytics ID --workspace DIR` | Scoped counts, gap burdens and the review queue | Inspection or source budget failure |
| `inquiry agenda ID --workspace DIR` | Administrative source, judgment, gap and action follow-up items | Inspection or output limit failure |
| `action propose --spec ACTION.json --workspace DIR` | Human-authored action and ID | Invalid alternatives, inquiry membership, lineage or source closure |
| `action review ID --spec REVIEW.json --workspace DIR` | Independent accepted/rejected decision and ID | Unknown action, invalid attribution or chronology |
| `action record-outcome ID --spec OUTCOME.json --workspace DIR` | Evidence-linked observations and computed consulted-review status | Invalid evidence, alternatives, consulted decisions or chronology |
| `action inspect ID --workspace DIR` | Proposal, status from verified decisions, every retained review/outcome and its eligibility, and input freshness | Unknown action or invalid object bytes |
| `provenance trace ID [--depth N] [--nodes N] [--edges N] --workspace DIR` | Field-labeled forward and selected reverse links | Input or traversal budget exceeded; no partial trace |
| `frame derive --spec DERIVATION.json --workspace DIR` | Operation, output frames and IDs | Incomplete mapping, invalid lineage/arity |
| `frame relate --spec RELATION.json --workspace DIR` | Scoped proposal with preserved inputs | Invalid endpoints, premises or attribution |
| `frame review ID --spec REVIEW.json --workspace DIR` | Independent operation review ID | Missing operation or attributable review |
| `frame inspect ID --workspace DIR` | All reviews and explicit disagreement | Unknown operation |
| `configuration compare LEFT RIGHT --workspace DIR` | Exact deltas and both validity reports | Missing saved configurations |
| `render INQUIRY_ID --output FILE.html --workspace DIR` | Offline HTML and content receipt | Oversized payload, occupied output, unavailable filesystem or published HTML with unverified durability |
| `dashboard INQUIRY_ID --output FILE.html --workspace DIR` | Portable operator HTML and content receipt | Oversized payload, occupied output, unavailable filesystem or published HTML with unverified durability |
| `p3if source-citation IMPORT KIND DECLARATION_ID` | Source hash and exact span of a stable declaration, or null after verified absence | Unknown import, invalid kind or unavailable source replay |
| `p3if change-citations BEFORE AFTER` | Source hashes and a proof page over genuine transition events | Incompatible framework scope, invalid offset or unavailable replay |
| `serve --workspace DIR [--port N] [--write]` | Runs the loopback dashboard and prints its URL | Missing workspace, invalid port or bind failure |
| `bundle export --output FILE.zip --workspace DIR` | Deterministic all-object archive receipt | Invalid workspace, observed concurrent change, occupied output, or published archive with unverified directory durability |
| `bundle inspect FILE.zip` | Byte, schema and semantic integrity receipt | Archive budget, traversal, canonical or graph failure |
| `bundle import FILE.zip --destination DIR` | Verified fresh workspace receipt | Occupied target, unsupported publication primitive or invalid archive |

Expected FOLIO boundary exceptions emit `{"error": "…"}` on stderr and exit 1. A completed `verify` or `compose` emits its result on stdout and exits 1 if `valid` is false. CLI usage errors, such as a missing required argument, use Typer's diagnostic output and exit 2. Data commands generally emit JSON. `p3if export` writes interchange bytes, `schemas` prints the output directory, and `serve` prints `FOLIO dashboard at URL` with the exact loopback URL. Workspace commands accept `--workspace` and default to `.folio/library`, with `.folio/demo` as the default for `demo`. [P3IF command examples](p3if.md#import-inspect-and-replay-from-the-command-line)

Read commands open an existing workspace without creating missing directories. `Store(path)` explicitly creates a new workspace; `Store(path, create=False)` refuses missing areas. `put_records(tuple_of_records, store)` parses and validates the pending graph and its retained dependencies, then publishes dependencies before consumers. Input tuples may be in reverse dependency order. Returned IDs preserve caller order. An I/O failure can leave a dependency-complete published prefix.

## Typed services and workload bounds

Structured source services are `ingest_structured`, `read_document_text`, `read_source_structure` and `validate_source` in `folio.source`. Use `folio.search.search_literal` for exact search and `folio.reanchor` for reviewed quote relocation. Inquiry creation and inspection live in `folio.inquiry` and `folio.inquiry_report`, frame operations in `folio.operations`, and configuration comparisons in `folio.configuration_diff`. Portable workspace services are `export_workspace`, `inspect_bundle` and `import_workspace_bundle` in their respective bundle modules. `folio.viewer.build_offline_viewer` and `folio.operator_dashboard.build_operator_dashboard` publish the HTML exports. [Typed workflows](workflows.md) · [Generated schemas](../schemas/)

Both HTML builders raise `folio.viewer.OfflinePublicationError` if the file was published and subsequent cleanup or directory synchronization failed. Its `destination` gives the published file path. This case reaches the CLI's JSON error boundary with an unverified durability diagnostic.

`folio.source_verification.SourceVerification(store, records=None)` owns one verification context. Use `read_document(id)` and `read_anchor(id)` to read and observe retained records. `document(document)` returns one `ExtractedSource` containing exact text and structure. `anchor(anchor)` replays and verifies the quotation and context. `structure(structure)` checks a saved map. A supplied mapping may contain pending records and must be owned and validated by the caller. The context caches successful extraction by both exact hashes and complete parser provenance, reuses completed ancestry, and rechecks used file hashes, versions and directory identities before successful exit. Its finite caches apply to that operation. `SourceUnavailableError` distinguishes missing material or unavailable parser provenance or backends from an integrity mismatch.

`folio.record_validation.RecordValidation` shares that source context when validating or observing complete closures. Eligibility states are `verified`, `unavailable` and `mismatch`; they describe the observed required closure independently of revision freshness. `folio.reporting.build_report(records)` remains a pure model projection with `unchecked` citation eligibility by default. Inquiry inspection supplies observed eligibility and keeps unavailable or mismatched closures out of current coverage. Parallel assessment resolution operates per anchor/frame/position and retains all raw cells.

`InquiryInspection.cells[].scopes` labels each displayed assessment as `authored_here`, `projected` or `origin_unknown` and lists witness anchors outside the viewed selection. `InquiryInspection.coverage` keeps each position's numerator, denominator, contributing anchors and exclusion counts in one row. `folio.inquiry_coverage.coverage_rows(inspection)` computes it from the enumerated cells. `InquiryInspection.passage_coverage` and `cells[].passage_status` report the per-passage projection, computed by `folio.inquiry_coverage.passage_coverage_rows(inspection)`. `OperatorAnalytics.cells[]` supplies `projection`, `origin_inquiry_id`, `outside_witness_ids` and `witness_for` to the live and operator dashboards. These fields are derived during inspection. [Unit of a coverage cell](contracts.md#unit-of-a-coverage-cell)

Manual action services are `propose_action`, `review_action`, `record_action_outcome` and `inspect_action` in `folio.actions`. Request models live in `folio.action_models`. Inspection evaluates the action's required closure and preserves retained review and outcome history with observed eligibility. `folio.inquiry_agenda.build_agenda(inspection)` projects existing diagnostics and histories into an `InquiryAgenda` whose order has no scientific rank. [Action specifications](actions.md)

`folio.provenance.trace_provenance(records, root_id, limits=TraceLimits())` is a pure typed reference traversal. Defaults cap input at 10,000 records and 50,000 examined references, and traversal at depth 16, 1,000 record nodes and 4,096 edges. Library callers may tighten those caps; CLI flags control depth, record nodes and edges. Reverse traversal includes reviews, derivation creators and revisions. Missing records remain visible; blob and fingerprint nodes are unchecked terminals. `integrity_checked` is always `false`. Use source replay and workspace verification when the declared graph alone is insufficient.

The trace CLI and inquiry inspection admit at most 10,000 regular records, 16 MiB per record and 64 MiB of record bodies in total. They check names and sizes before reading record bodies. Trace reads only records. Inquiry inspection also replays referenced sources within 32 MiB per stored source or text blob and 128 MiB of replay reads per operation. Those limits refuse the whole inspection explicitly. Missing or mismatched referenced material remains an integrity observation. Use `verify` for a full workspace integrity check.

Bundle format remains `0.2`. Before publication, import failures can raise `BundleImportError` with a retained `staging_path`. If parent-directory synchronization fails after publication, `BundleExportPublicationError` identifies the published `bundle_path` and `BundlePublicationError` identifies the published `workspace`. Both set `published=True` and `durability_verified=False`. These errors reach the CLI's JSON error boundary. Use `bundle inspect` for an already published archive or `verify` for an already published workspace before deciding whether to retry at a fresh destination. [Workspace transport](workflows.md#transport-the-complete-retained-workspace)

Supported policy exclusions are `review:unreviewed`, `review:approved`, `review:rejected`, `review:changes_requested`, `anchor:<existing-id>`, and `document:<existing-id>`. Review predicates apply to current citation-eligible judgments. Explicit anchor or document exclusions cover that named unit. An unsupported selector makes the comparison unavailable.

## Local dashboard HTTP routes

The service uses the exact `http://127.0.0.1:PORT` origin and binds one workspace. Use full lowercase SHA-256 record IDs in paths and receipt fields that identify retained records. P3IF declaration IDs are separate, domain-defined strings. Query values must be URL-encoded. Unknown or repeated query names are rejected.

For a read-only check, start the synthetic dashboard and substitute the printed port.

```sh
base=http://127.0.0.1:PORT
curl --fail-with-body "$base/api/workspace"
curl --fail-with-body --get --data-urlencode 'q=small trial' "$base/api/search"
```

The dashboard's standard read routes cover corpus and inquiry discovery, source replay, and actual P3IF change events. Use the local `p3if source-citation` CLI for a standalone declaration proof and `p3if change-citations` for compact proof pages.

| Read route | Parameters and result |
|---|---|
| `GET /api/workspace` | `document_offset` and `timeline_offset` page documents and timeline events independently. The response includes corpus totals and a canonical record-set digest. |
| `GET /api/inquiries` | `q`, `limit`, and `offset` filter and page the inquiry catalog |
| `GET /api/inquiries/{id}` | Exact inquiry, analytical projection, issues, and policy comparisons |
| `GET /api/search` | Required `q` accepts 1–256 codepoints. `limit` defaults to 30, with a maximum of 50 hits. `offset` pages hits, `document_offset` resumes a document window, and `source_start` gives a starting codepoint offset inside its first document. Read scan coverage alongside the hits. [Search continuation](live.md#search-and-follow-provenance) |
| `GET /api/provenance/{id}` | Supply both `start` and `end` for a half-open excerpt range of up to 4,096 Unicode codepoints. `link_offset` pages record links independently. |
| `GET /api/authoring` | Same-origin capability response with write mode and request size limits |
| `GET /api/authoring/choices` | Capability-protected document, anchor, or frame choices. Use `kind`, `offset`, and optional `document_id` for anchors |
| `GET /api/authoring/assessment-context/{id}` | Returns capability-protected evidence and assessment context for the inquiry. Pair `anchor_id` with `frame_id`. Use `offset` to page that pair's history |
| `GET /api/p3if` | Retained framework catalog, paged by `offset` and optionally filtered by exact `framework_id` |
| `GET /api/p3if/{id}` | Replayed interchange and frame provenance, with `axis`, `offset`, and optional `q` for a filtered window |
| `GET /api/p3if-analysis/{id}` | Public sparse analysis of one exact retained import |
| `GET /api/p3if-compare/{id}?against={id}` | Public stable-ID delta over two verified imports with the same framework ID |
| `GET /api/p3if-audit/{id}?against={id}` | Public reproducibility audit of the exact retained bytes, canonical identities, and declared differences |
| `GET /api/p3if-transition/{id}` | Supply `against` and optionally `offset`. Returns the public fixed-axis projection and one window of at most 256 events. The response includes `offset`, `total`, and `next_offset` |
| `GET /api/p3if-change/{id}` | Supply `against`, `kind`, and `event_id`. Replay one declared change and return both source receipts, with JSON Pointer, half-open Unicode and UTF-8 byte spans, and full quotation SHA-256 on the sides that exist |
| `GET /api/p3if-inquiry-audit/{id}` | Replay saved comparison references for an exact inquiry and inspect its selected anchor, assessment, citation, and review evidence |

### Authoring contract

Write mode requires the exact `Origin`, `Sec-Fetch-Site: same-origin`, and the running service's `X-Folio-Token` capability. The capability state GET requires same-origin browser context, while protected choices and assessment context also require the token. Use `application/json` unless the route calls for raw bytes. Requests need `Content-Length` and use no transfer or content encoding. JSON writes are bounded to 128 KiB. The authored objects and receipts identify the resulting immutable record or a previously published matching record where retry is supported. [Live service boundary](live.md#local-service-boundary)

| Write route | Request and receipt |
|---|---|
| `POST /api/authoring/documents` | Set `format` to `txt`, `md`, `docx`, or `pdf`. Send raw source bytes as `application/octet-stream`. Returns document and structural-map identities |
| `POST /api/authoring/anchors` | `document_id`, `start`, `end`, and `exact`. Returns the verified anchor and ID |
| `POST /api/authoring/inquiries` | Version-one `InquirySpec`. Returns the inquiry and ID |
| `POST /api/authoring/inquiry-passage-revisions` | `inquiry_id`, `anchor_id`, and optional `include_document`. Returns a successor inquiry with that exact selection |
| `POST /api/authoring/assessments` | `LiveAssessmentSpec` with inquiry, target anchor, exact frame, assessor, rationale, and explicit observations. Returns an unreviewed assessment and ID |
| `POST /api/authoring/assessment-revisions` | `LiveAssessmentRevision` supplies the same draft fields plus `assessment_id` for the current changes-requested predecessor. Returns a new unreviewed assessment and ID |
| `POST /api/authoring/reviews` | `inquiry_id`, `assessment_id`, `reviewer`, `status`, and `note`. Returns a reviewed successor and ID |
| `POST /api/authoring/p3if-preview` | Exact local interchange file as `application/octet-stream`, up to 4 MiB. Returns a validation and projection preview |
| `POST /api/authoring/p3if` | Exact local interchange file with the same binary framing. Returns the retained import, source, and projected frames |
| `POST /api/authoring/p3if-change` | JSON with `before_import_id`, `after_import_id`, `kind`, and `event_id`. Replays the change and retains exact native anchors, then returns document, frame, and anchor IDs for a draft |

Generated request and receipt schemas describe the full fields. The source, selection, and lineage checks run at publication time. [JSON Schemas](../schemas/) · [Dashboard workflow](live-authoring.md)


### HTTP error and paging semantics

The managed error envelope has this shape. Messages omit private workspace paths and excerpts.

```json
{"error":{"code":"...","message":"..."}}
```

| Status | Operator action |
| --- | --- |
| `400 invalid_query` | Check allowed names, URL encoding, and numeric bounds. |
| `403 origin_refused`, `read_only`, or `authoring_refused` | Open the exact loopback origin. Authoring needs a write-enabled service and its current capability. |
| `404 record_missing` or `p3if_change_missing` | Verify the full record ID or the selected import pair, event kind, and stable event ID. |
| `409 assessment_conflict` or `inquiry_conflict` | Reopen current history before changing a version. |
| `422 workspace_unavailable` or `authoring_unavailable` | Check source availability, schema and selection, and operation bounds. A scope mismatch in P3IF comparison has its own `p3if_comparison_scope` code. |
| `503 busy` | Wait for the serial workspace work slot and then retry. The service sends `Retry-After: 1`. |

Follow the continuation fields for the endpoint. Search may return `next_match` to continue at a particular codepoint or `next_document_offset` to continue in another document. The scope, stop reason, and workspace digest describe the observation behind each page. Reload related observations if the digest changes between pages. [Search continuation](live.md#search-and-follow-provenance)
