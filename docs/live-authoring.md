# Author an inquiry and review its assessments

Use **Author workspace** to retain a document, save a verified quotation, and create an inquiry. Open an exact inquiry version from the catalog to add evidence, author assessments, and respond to a review. Start in a synthetic workspace with `uv run folio demo --workspace .folio/demo` when practicing these steps.

```sh
uv run folio serve --workspace .folio/demo --write
```

Set `--workspace` to the existing workspace you intend to change. Open the exact loopback URL printed in the terminal. Authoring is available for that server session. [Service and capability boundary](live.md#local-service-boundary)

## Ingest a source

Choose a local TXT, Markdown, DOCX, or PDF file and select **Ingest document**. FOLIO retains the original bytes, exact extracted text, parser provenance, and structural locators. The receipt shows the immutable document ID. Repeating intake of identical bytes with the same parser returns the same document and structure IDs.

## Save an exact passage

Select **Select an anchor** from the intake receipt, use **Select as anchor** on a verified search hit, or open an existing document by its full SHA-256. Select text inside the verified excerpt or enter a start and an exclusive end in Unicode codepoints. The browser translates its native selection offsets to codepoints before sending the range.

A saved anchor binds the quotation and its half-open Unicode codepoint offsets to the exact Document record. The Document identifies the raw source, extracted text, and parser. [Identity and offset conventions](sources.md#identity-and-units)

Use **Verify span** to check a numeric range outside the visible excerpt. Review the displayed quotation and select **Save exact anchor**. FOLIO replays the source and checks the submitted quote before appending the anchor.

## Create an inquiry

Use the saved passage in an inquiry or select retained documents, passages, and frames from their pickers. An inquiry can include passages only from its selected documents. Enter the title, stable key, question, definition, scope, and selection rationale, then select **Create inquiry**. The resulting declaration opens in the inquiry inspector and appears in the catalog; the confirmation's **Open inquiry** button reopens it.

Authoring adds immutable records to the selected workspace. Opening a source, choosing a passage, and editing a draft are read-only actions. File intake, anchor publication, and inquiry creation each require their own explicit submission.

## Author an evidence-backed assessment

Select **Open inquiry** on its catalog row, then select **Author and review assessments**. Choose an exact passage and frame from that inquiry. Use the frame's position definitions to record which observations you actually made. Observed or conflicting positions require a citation from the inquiry. Set a relation for each citation and open its exact quotation to check the source, Unicode offsets, and parser. Supply the claim's attribution when you cite evidence, and give the assessment an assessor and rationale. Missing observations can retain their own state without a stance or confidence value.

Saving retains the exact frame and passage, the cited evidence, and a run that names the assessor and original inquiry. FOLIO checks the cited passages against the original source bytes when it saves. A verified citation establishes source integrity. The relation and judgment remain attributable interpretations.

## Review a retained assessment

Open a current unreviewed assessment and inspect its observations, rationale, and exact citations. Select **Review this assessment**, enter a reviewer, choose **Approved**, **Rejected**, or **Changes requested**, and explain the decision in the review note. **Publish review** retains a successor with the same judgment, run, and evidence. FOLIO rechecks the source closure and preserves the original unreviewed assessment. The reviewer field records attribution supplied by the operator. Authentication and reviewer independence require separate evidence.

## Add evidence and respond to changes requested

1. Find a passage that addresses the review note. Search for the wording or open the document by ID. Verify the source and save an exact anchor as described above. Copy the anchor's full SHA-256.
2. If that anchor is outside the current inquiry selection, open the latest inquiry and select **Add exact passage to inquiry**. Enter the **Passage SHA-256** and select **Verify passage** to check the quotation and source. For a source outside the inquiry's selected documents, explicitly choose **Also select this passage’s source document**. **Save new inquiry version** retains the predecessor and adds the exact passage to the successor's selection. The question, existing selections, and frame definitions are carried forward.
3. In the inquiry with the required evidence, open **Author and review assessments**. Choose the original assessment's target passage and exact frame. Use the new passage as a citation within that assessment, rather than as its target. Open the current **Changes requested** assessment and select **Revise this assessment**.
4. Review the carried-forward observations, attribution, and citations. Update the rationale to explain what changed, edit the observations addressed by the review, and attach the new citation to the relevant observation. Verify its quotation, offsets, source hash, and parser before saving. An assessment revision preserves its target anchor and frame, retains a new run, and starts **Unreviewed**.
5. Open the new unreviewed assessment in the inquiry where you saved it. Verify its evidence and select **Publish re-review**. In **Assessment history**, compare the initial assessment, the changes-requested decision, and the revised assessment. A later approval applies to the revision reviewed. Earlier decisions and citations remain available.

For example, a passage about immutable source IDs can support an identity observation. If the reviewer asks for proof of parser replay, select a separate passage that explains rerunning the recorded parser and checking the extracted text. Cite it for the replay observation and retain the original citation for identity.

The dashboard uses the exact selected inquiry version. An assessment can be revised from the inquiry where its current head originated or from a descendant inquiry that retains its target and frame. If another publication supersedes the selected assessment or inquiry, reopen the latest history before trying again.

## Follow one teaching thread

Two executable cases teach the same cycle with simulated roles. In the synthetic [worked inquiry](manuscript.md#a-trial-note-acquires-a-qualifying-passage), the steps above take one assessment from **Unreviewed** through **Changes requested** to a revision that starts **Unreviewed** and is then **Approved**. The public [A04 case](p3if.md#follow-a-public-p3if-change-into-folio) starts in the P3IF workbench instead. Retain its exact change anchors, add them to an inquiry draft, author an assessment that cites both the **Before (baseline)** and **After (comparison)** quotations, and publish a review. Each case passes through exact evidence, inquiry scope, assessment, reviewer decision, and retained result. [One teaching thread](manuscript.md#an-evidence-chain-shared-by-both-cases)

Each published review stores an aware timestamp. The live service records it in UTC, and **Recorded time** in the overview places it with runs, actions, and outcomes. A P3IF snapshot stage has order only. Keep that difference in mind when an assessment cites a change: the stage says which snapshot came first in the comparison, while the review time says when the decision was retained.

## Check the published chain

After authoring, select the inquiry's exact ID and follow its target anchor, frame and cited evidence. Use the provenance inspector to open the citation quotation and parser identity. Use the history panel to navigate predecessors and determine which decision belongs to which assessment. A successful replay verifies the retained source and location. The judgment, rationale, and review remain attributed records.

Run `folio source validate DOCUMENT_ID --workspace DIR` for source replay and `folio verify --workspace DIR` for workspace integrity. The [portable operator dashboard](operator.md) exports a read-only view of one inquiry. For before/after JSON declarations, use the [P3IF transition workflow](p3if.md#explore-a-transition-and-cite-a-change).
