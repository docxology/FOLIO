# Protect local workspaces and exports

FOLIO processes sources locally. The optional dashboard serves packaged assets on IPv4 loopback. The kernel and dashboard emit no telemetry, call no external model, and use no cloud fallback. Dependency installation uses the configured package index. After installing dependencies, `uv run --offline --no-sync` uses the prepared environment without synchronizing it.

## What a disclosure contains

| Artifact | Scope to check before sharing |
| --- | --- |
| Workspace or portable ZIP bundle | Plaintext source bytes, extracted text, typed records, histories, and unreferenced objects in the retained set. A bundle packages integrity checks and provides no confidentiality. |
| Offline viewer or operator HTML | Plaintext source text, exact passages, and provenance for the selected inquiry. Embedded pagination changes the displayed window and leaves the underlying export contents intact. |
| P3IF exact replay receipt | Detailed change evidence carries retained identities and quotation previews. A compact `source-citation` or `change-citations` receipt omits text and carries hashes, stable declaration IDs, and original locations. Those values can still identify a source to someone who holds it. |
| Logs and screenshots | Local paths, capabilities, named reviewers, rationales, exact excerpts, and visible histories can disclose sensitive material. Check the full visible area before sharing. |

A repository's private visibility does not authorize retention or publication of real participant data, tokens, or copyrighted corpora. Keep plaintext in trusted storage with appropriate OS permissions and encryption. Demo material is synthetic. The repository ignores `.folio/`, environments, caches, and build outputs. [P3IF citation interfaces](p3if.md#verify-citations-from-a-retained-snapshot)

## Trust boundaries

Imported JSON and source passages are data. Typed parsing, safe content-addressed names, symlink refusal, and reference verification constrain how that data enters the workspace. SHA-256 identifies bytes. Authorship, confidentiality, scientific validity, and recovery from whole-workspace replacement require separate controls.

The live service exposes the selected workspace to permitted local clients while it runs. A write request needs same-origin browser headers and the running service's capability. The capability gates a route. Reviewer and assessor fields retain supplied attribution and do not authenticate the named person. Run the service for the time you need it and keep capabilities out of shared output.

Portable viewers fetch no external fonts, scripts, or sources and render embedded source content as text under a restrictive Content Security Policy. Parser inputs have finite admission and decoding budgets. The PDF worker provides a process boundary. OS isolation and memory containment are separate controls. [Parser replay and limits](sources.md)

A provenance trace follows typed record, blob, and fingerprint identities. Unchecked terminals are visible. Exact source verification additionally checks content and parser replay. Operation-owned caches release used material after revalidating it and create no separate persistent content index.

## Retention and future integration

Object retention is append-only. Versions preserve exact prior records, including review decisions, outcomes, consulted-review IDs, rationales, and source-gap excerpts. An outcome can be recorded without acceptance. FOLIO has no background deletion or retention scheduler. Operators control workspace copies, archives, and exports.

Any future cloud adapter requires explicit permitted data classes, a named provider, endpoint and model, bounded retries, validated outputs, recorded revision, prompt and retrieval identities, and consent before egress. Local failures must abstain or error. Provenance rationales should exclude secrets and hidden reasoning.
