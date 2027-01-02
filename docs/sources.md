# Ingest sources and cite exact passages

FOLIO retains original bytes in `sources/`, extracted UTF-8 in `texts/`, and typed Document and SourceStructure objects in `records/`. Each object is addressed by its SHA-256.

## Identity and units

| Identity or location | What it binds |
| --- | --- |
| Source SHA-256 | The original file's exact bytes. |
| Text SHA-256 | The exact extracted representation encoded as UTF-8. |
| Document ID | The canonical Document record, including both hashes, parser provenance, and any declared predecessor. |
| Anchor ID | The canonical Anchor record, including its Document, quotation, offsets, and context. |
| Structural locator | A location assigned by the recorded parser, such as a specific PDF page or a DOCX paragraph. |

Filenames, file timestamps, and source paths are external labels. Parser name, backend version, and extraction policy are identity fields. Anchors use half-open Unicode codepoint offsets into extracted text. For example, the excerpt `é` in `AéB` occupies codepoints `[1, 2)` and bytes `[1, 3)` in UTF-8. UTF-8 byte offsets are included where the source and extracted text are the same representation, as in [P3IF citation proofs](p3if.md#verify-citations-from-a-retained-snapshot).

## Replay a source or quotation

```sh
folio source ingest PATH --workspace DIR
folio source outline DOCUMENT_ID --workspace DIR
folio source validate DOCUMENT_ID --workspace DIR
folio resolve ANCHOR_ID --workspace DIR
folio verify --workspace DIR
```

Use the intake receipt's exact Document ID as input to `outline` and `validate`. The outline reconstructs the map even for older text documents with no retained map. Source validation checks both content hashes, recognized parser replay, and revision ancestry. `resolve` checks a saved quotation and its context. The broader workspace verifier also validates retained SourceStructure objects, including their locators and extraction limitations. Inspection and replay add no workspace records.

## Extraction policies

New PDF records identify their parser as `folio.pdf.pypdf` with version `7.2.0-policy1`.
For records created with `7.0.0-policy1`, use the original locked FOLIO
environment from commit `b6e99f1e5e06`.
This version reports the older backend as unavailable. To use the current
extractor, import the original PDF as a new record and verify its anchors.
Keep the original record and citation history intact.

UTF-8 text/Markdown remains exact, including CRLF and combining characters. No normalization or inferred sentence splitting changes offsets. File intake checks that the input's identity and version stay stable while it reads the bytes. DOCX extracts paragraphs from the main document body and tables in document order, joining adjacent runs and retaining tabs/breaks under the recorded policy. Header/footer, drawing and other unsupported story content is reported explicitly. PDF extracts each page's text layer using exactly `pypdf==7.2.0`. Page text is separated by `\n\f\n`, with `pdf/page/N` locators. Empty pages are unavailable regions. Entirely empty text layers, encrypted PDFs, and malformed PDFs fail explicitly. Extraction depends on the text layer. Images, reconstructed mathematics, and visual reading order are outside the extraction contract.

Extracted PDF text follows the text layer, which can differ from the order a reader sees. A tested synthetic page draws a footnote, “Observed only in adults.”, lower on the page and earlier in the content stream than the sentence it limits, “Recovery improved after treatment.” The extraction returns the footnote first. Both anchors replay exactly and carry the locator `pdf/page/1`, which names the page and no position on it. Check the visual context of a quotation in the original file before relying on the order of two extracted passages. Three outcomes stay separate: an unsupported region inside an accepted file is reported as an unavailable region, a file the policy refuses publishes no document, and a search that finds nothing in accepted text is a valid empty result.

DOCX provenance records the runtime Expat version and extraction policy. New ingestion uses `folio.docx.expat` with `<runtime Expat version>-policy3`. Paragraph properties such as tab-stop definitions contribute no text. Tabs in text runs remain. Current-backend policy1 and policy2 documents remain recognized: replay applies the same hardened admission while preserving their recorded provenance, exact text, structural locators and IDs. Inputs beyond the hardened boundary fail explicitly and are never silently rewritten. A different Expat backend version is unavailable for replay rather than assumed compatible. Expat 2.7.2 or later is required. PDF provenance similarly requires the pinned pypdf backend and recorded policy.

## Workload and replay limits

Default limits are 32 MiB input, 8 MiB extracted UTF-8, 1,000 PDF pages and 100,000 source regions. DOCX admission limits archive count, member and expanded sizes, compression ratio, XML depth, node count and decoded text. Namespace URIs and individual expanded element/attribute names are limited to 4 KiB. Aggregate expanded names, namespace declarations and attribute names/values are limited to 4 MiB across parsed package parts. Emitted structural locator/reason metadata has a separate 4 MiB budget. Names are admitted before tree retention, and structural metadata is admitted before retaining output regions; namespace expansion cannot bypass these aggregate limits. Unsafe paths, duplicate/case-alias members, symlinks, encryption, DTDs and entity declarations fail. Library callers may tighten `IngestLimits`, never expand the policy caps.

These are new-ingestion limits. Retained `folio.utf8` version 1 documents replay under their original uncapped UTF-8 policy, preserving v0.1 anchors accepted before these caps existed. Search, inspection, viewer and bundle operations impose their own finite scope/output limits and may explicitly refuse large retained collections.

Source reads and graph validation use an operation-owned `SourceVerification` context. Exact source/text hashes and complete parser provenance key successful extraction reuse; completed ancestry is reused within finite caches. One extraction supplies both text and structural maps during inquiry inspection. Before accepting successful exit, the context reopens used files, checks their directory/file identities and change indicators, and streams their hashes again. Rewrites, replacements, removal and symlinks invalidate that operation. Its own cache is released on exit and does not authorize later reads or bypass legacy UTF-8 replay. Verification, publication, authoring and report paths always open their own context without a shared index. Of the read-only live reads, only literal search and provenance also pass the process-wide `LITERAL_INDEX`; the workspace view and the inquiry list reuse the record-snapshot and projection caches without a source-replay index. That index offers an earlier successful replay only under the same `INDEX_VERSION`, source hash, text hash and parser provenance, and the borrowing context still streams SHA-256 over the live `sources/` and `texts/` objects and confirms the recorded backend before it uses the extraction. A hit saves the parser run, not a check. A missing object or unsupported recorded backend is an unavailable source. Wrong bytes, a shifted quotation, or different replay output is an integrity mismatch. A successful operation verifies the material it used at the time it ran.

PDF parsing runs in a fresh owned POSIX worker with a 15-second parent wall deadline and a 10-second CPU limit. The parent terminates and reaps its process group on timeout. Nonzero decoder/stream limits constrain common expansion paths. These controls bound workload and process lifetime. A separate OS policy is needed for process-memory and network isolation. The parser invokes no network adapter. Unsupported platforms fail explicitly.

The implementation follows the [WordprocessingML body/paragraph/run structure](https://learn.microsoft.com/en-us/office/open-xml/word/structure-of-a-wordprocessingml-document?tabs=cs), checks the [Python XML security guidance](https://docs.python.org/3.15/library/xml.html), applies [ZIP decompression precautions](https://docs.python.org/3.15/library/zipfile.html#decompression-pitfalls), and uses pypdf's [public configuration interface](https://pypdf.readthedocs.io/en/stable/modules/configuration.html). These sources explain formats and parser controls; FOLIO's deterministic extraction and admission rules are project design choices.
