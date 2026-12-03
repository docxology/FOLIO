# Explore sources and provenance in the live dashboard

The dashboard observes one retained workspace. It combines corpus discovery, literal search, exact provenance inspection, inquiry analytics, and the P3IF workbench. For a first run in a checkout, seed a synthetic workspace and open it read-only.

```sh
uv run folio demo --workspace .folio/demo
uv run folio serve --workspace .folio/demo --port 0
```

For existing material, pass the directory containing `sources/`, `texts/`, and `records/` to `--workspace`. The command prints the exact IPv4 loopback URL. Port zero selects an available port. Press Ctrl+C in the terminal to stop the service. Add `--write` to enable [workspace authoring](live-authoring.md).

## Explore the corpus

| View | Reading the marks and counts |
| --- | --- |
| **Corpus space** | Each document has coordinates for retained anchors, declaring inquiry versions, and attributed assessment records. Coincident marks share a count. Drag to orbit, use the camera buttons or arrow keys, or choose a planar view. **Source data and exact values** exposes the same documents in a keyboard-accessible table. |
| **Recorded time** | The timeline shows explicit timestamps from retained runs, reviews, actions, and outcomes in UTC. Scrub or play to select an event. A matching document on the current plot lights up. The strip uses elapsed time. |
| **Revision links** | Shows declared predecessor links independently of the timeline. An ancestry relationship may have no recorded time. |
| **Inquiry catalog** | Find retained declarations by title, key, question, or ID and open a specific version with **Open inquiry**. Filter assessment cells by frame or source, inspect verified passage denominators, and follow exact record links. |
| **Corpus breakdown** | Counts canonical retained records, including historical and unreviewed rows. An inquiry or source inspection evaluates citation eligibility for its own scope. |
| **P3IF workbench** | Browse retained frameworks and compare two exact snapshots. Choose **3D**, **Properties × Processes**, **Properties × Perspectives**, **Processes × Perspectives**, or **Table**. Axes are categorical, with one fixed rank per stable ID. **Snapshot stage (ordered, not dated)** moves from **Before (baseline)** to **After (comparison)** and carries no acquisition time for either snapshot, unlike **Recorded time**. **Previous mark** and **Next mark** step through plotted marks from the keyboard. [P3IF comparison workflow](p3if.md#explore-a-transition-and-cite-a-change) |

The dashboard refreshes its overview every 30 seconds while the page is visible and the inspector is closed. Use **Refresh workspace** to request a new observation or the footer control to pause automatic refresh. A saved change triggers another refresh if an observation is already in progress. When a concurrent write interrupts an observation, the previous view is marked until the next successful refresh.

## Search and follow provenance

Literal search matches exact, case-sensitive, overlapping occurrences. Paste the wording with line breaks and use **Match CRLF line breaks** for sources with CRLF endings. Hits are ordered by document SHA-256 and half-open Unicode codepoint offsets. Open a hit to verify its source and text hashes, extraction policy, and structural locators.

The search receipt reports checked and verified documents, unavailable sources, unsupported regions, and whether the result or replay budget stopped the scan. Use **Next matches** to continue through many occurrences or **Continue with next documents** after a replay limit. **Previous matches** returns to the preceding page across either continuation. Before treating an empty result as a claim about the corpus, check the reported scope and unavailable regions. The workspace digest binds the observed set of canonical record IDs. It does not by itself certify the source bytes.

For local API clients, page with `next_offset` while it is present. If it is null and `next_match` is present, pass that object's `document_offset` and `source_start` as query parameters with a zero hit `offset`. This resumes at the first unreturned Unicode codepoint match. Keep `source_start` fixed while paging with `next_offset` in that window. After a replay limit use `next_document_offset` with both `offset` and `source_start` reset to zero. Compare `workspace_sha256` across pages and restart if it changes.

Repeated views and searches may reuse earlier work, under fixed conditions. A projection belongs to one workspace generation, named by that workspace digest; publishing any record starts a new generation. A parsed record is reused only while its file version is unchanged. An earlier extraction is reused only for the same source hash, text hash, and parser provenance, after the request re-hashes both stored objects and confirms the recorded backend. When a codepoint-trigram filter is available, it can skip a digest-verified document that lacks part of the query. It never creates a hit. Every hit still comes from an exact match in the verified text, so an empty result keeps the same meaning with or without reuse. [Reuse without new authority](manuscript.md#replay-outcomes-and-verified-reuse)

Use **Inspect ID** with a full record SHA-256. When you arrive from a P3IF change, the inspector keeps a **Comparison snapshot roles** panel for the selected pair and marks the role you are viewing while you follow links or go Back. Follow outgoing fields and incoming references to related records. The inspector identifies missing records and distinguishes an unchecked blob reference from a replayed quotation. Source excerpts and record links page independently. Canonical JSON is disclosed for records up to 256 KiB.

## Local service boundary

The service serves packaged assets on IPv4 loopback. Any permitted local client can read the selected workspace while the service is running. Write-capable requests require the same-origin browser context and a capability issued by that running service. Assessor and reviewer names are operator-supplied attribution.

Plot windows contain up to 500 documents and timeline windows up to 1,000 events. The response ceiling is 8 MiB. Up to eight simultaneous connections let a browser load assets concurrently. Exact replay and authoring share one workspace-operation slot. If it is busy, wait for the current operation and reopen the requested view. A source replay already in progress is governed by its parser's own limits.

Use [exact sources](sources.md) to diagnose parser or source limitations, [privacy and trust](privacy.md) before sharing material, and the [operator export](operator.md) for a portable HTML snapshot of one inquiry.
