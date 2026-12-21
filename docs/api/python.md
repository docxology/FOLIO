# Python module map

The [package root](../../src/folio/__init__.py) exports `FolioError`, the
base `Record` model, and `record_id`. Import workflow functions from the
feature modules below. See the [installed Python example](../api.md#python-interfaces-and-integrity)
for an exact UTF-8 quotation round trip.

| Task | Import from | Contract |
| --- | --- | --- |
| Open a workspace | [`folio.storage`](../../src/folio/storage.py) | `Store(path)` creates the workspace areas as needed. Use `Store(path, create=False)` to require existing areas. |
| Parse, validate or retain records | [`folio.records`](../../src/folio/records.py) | `parse_record(bytes)` checks the record schema. `put_record` and `put_records` validate required references before retaining records. `load_records` reads canonical stored records, `load_verified_records` checks the required evidence closure, and `verify_workspace` returns a tuple of errors, empty on success. |
| Ingest a document or cite an exact span | [`folio.source`](../../src/folio/source.py) | `ingest` returns a document ID and model. `ingest_structured` also retains structural citation data and returns a receipt. `make_anchor` uses half-open Unicode codepoint offsets and returns an ID and anchor. `resolve_anchor` returns the verified quotation. |
| Search or relocate a citation | [`folio.search`](../../src/folio/search.py) · [`folio.reanchor`](../../src/folio/reanchor.py) | `search_literal` returns a bounded, case-sensitive literal search result. `propose_reanchor` retains candidates. `review_reanchor` records an explicit choice and can retain a replacement anchor. |
| Author and inspect an inquiry | [`folio.inquiry`](../../src/folio/inquiry.py) · [`folio.inquiry_report`](../../src/folio/inquiry_report.py) | `create_inquiry` validates and retains an inquiry from `InquirySpec`. `inspect_inquiry` reads memberships, histories and observed source eligibility into an `InquiryInspection`. |
| Derive frames and compare configurations | [`folio.operations`](../../src/folio/operations.py) · [`folio.configuration_diff`](../../src/folio/configuration_diff.py) | `derive_frames`, `propose_relation` and `review_operation` retain attributable operations and decisions. `compare_configurations` returns changes and validity results for the two retained configurations. |
| Record an inquiry action | [`folio.actions`](../../src/folio/actions.py) | `propose_action`, `review_action` and `record_action_outcome` retain human-supplied proposals, decisions and observations. `inspect_action` reads that history and its eligibility. |
| Report or follow evidence | [`folio.reporting`](../../src/folio/reporting.py) · [`folio.provenance`](../../src/folio/provenance.py) | `build_report` projects supplied records and any supplied eligibility observations. `trace_provenance` follows declared record links subject to its traversal limits. Inquiry inspection supplies the observed source eligibility for reports about a retained inquiry. |
| Read or retain graph interchange | [`folio.p3if_library`](../../src/folio/p3if_library.py) | `preview_p3if` inspects interchange bytes. `import_p3if` retains an import. `inspect_p3if`, `compare_p3if` and `audit_p3if` work with retained import IDs. [P3IF workflow](../p3if.md) |
| Export HTML or transport a workspace | [`folio.viewer`](../../src/folio/viewer.py) · [`folio.operator_dashboard`](../../src/folio/operator_dashboard.py) · [Bundle export](../../src/folio/bundle_export.py) · [Bundle inspection](../../src/folio/bundle_archive.py) · [Bundle import](../../src/folio/bundle_import.py) | Use the builders for an offline inquiry or operator view. Bundle services export an entire workspace, inspect an archive, or import it into a fresh destination. |

## Implementation boundaries

[Concrete record models and parsing](../../src/folio/record_types.py) define
the supported serialized kinds. [Record validation](../../src/folio/record_validation.py)
and [source verification](../../src/folio/source_verification.py) own
operation-scoped evidence checks. Application code can use the feature services
above for semantic writes and reuse verification contexts for bounded reads.
[Record contracts](../contracts.md) · [Typed services and limits](../api.md#typed-services-and-workload-bounds)

The [CLI dispatcher](../../src/folio/cli.py) routes commands to the feature
modules. The [local server](../../src/folio/live_server.py) owns HTTP routing
and request and response handling. Dashboard assets consume its route
contracts. Offline HTML builders handle portable views.
[CLI behavior](../api.md#local-command-line) · [HTTP behavior](../api.md#local-dashboard-http-routes)
