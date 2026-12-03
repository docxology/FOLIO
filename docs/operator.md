# Inspect coverage and export an operator dashboard

Use the portable operator dashboard to share an exact saved inquiry as a standalone HTML file. Use the [live workspace dashboard](live.md) for corpus discovery, search, interactive P3IF comparisons, or authoring.

## Export a synthetic inquiry

Run these commands from a FOLIO checkout, then open the output file locally. Choose a fresh output path for each export. The inquiry ID comes from the creation receipt or the catalog.

```sh
uv run folio demo --workspace .folio/demo
uv run folio inquiry create --spec examples/trial-inquiry.json \
  --workspace .folio/demo
uv run folio inquiry list --workspace .folio/demo
uv run folio dashboard INQUIRY_ID --workspace .folio/demo \
  --output operator.html
```

The catalog sorts by inquiry key, descending version, then record ID. The catalog digest identifies its ordered declarations across pages. Declared revision links identify the predecessor and whether it is retained. Catalog listing reads canonical record metadata without replaying sources.

## Read the operator view

| Question | What to inspect |
| --- | --- |
| What did the inquiry select? | The source filter limits passages and verified citations to one document. Frame selection changes assessment cells and gap contexts while passage counts continue to describe the declared selection. |
| How many judgments support this summary? | Each chart row counts actual selected anchor-position cells on a common count scale. Select a segment to see citations and retained judgments. |
| What needs follow-up? | The administrative queue separates open items from recorded outcomes. Inquiry-wide items stay visible with a frame filter. A source filter shows items assigned to that document. |
| Where is evidence missing? | Gap contexts count distinct document-frame-position combinations. Outside-selection intervals are defined against verified selected passages. One interval can occur in several contexts, and an unavailable source has no measured burden. |
| Which target is being compared? | Editorial targets cover the whole snapshot. Inspect the policy ID, denominator, exclusions, and unavailable values alongside the comparison. |

`folio inquiry analytics INQUIRY_ID` returns the same analytical projection as JSON. `folio inquiry inspect INQUIRY_ID` retains detailed history and canonical references. The export requires no network and includes retained source text and exact quotations in plaintext. Its 8 MiB ceiling applies to the generated HTML. Export refuses an occupied destination and leaves the workspace untouched. [Privacy and trust](privacy.md)

If `dashboard` or `render` reports that HTML was published with unverified durability, check the file at the reported path. To retry the export, select a fresh destination. [Python publication errors](api.md#typed-services-and-workload-bounds)
