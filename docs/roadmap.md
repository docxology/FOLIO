# Release scope and roadmap

## Released through 0.3

The v0.1 offline typed library and CLI, immutable identities, exact anchors, versioned frames, scoped relations, explicit composition constraints, evidence and assessment provenance, revision-aware reports, policies and abstention interface remain available.

Version 0.2 adds deterministic DOCX body/table text and PDF text-layer extraction with structural locators and pinned parser provenance; exact case-sensitive local search; explicit reviewed reanchoring; bounded inquiry membership, assessment cells and unassessed source intervals; merge/split/transform and scoped relation proposal records with independent reviews; exact configuration comparison; deterministic verified workspace bundles with nonreplacing import; and a self-contained offline HTML viewer.

Version 0.3 adds manually authored inquiry actions with qualified alternatives and falsification conditions, separate independent reviews, and evidence-linked recorded outcomes with exact consulted-review snapshots. The administrative inquiry agenda lists existing source, judgment, coverage and action work. Bounded provenance traversal labels fields and reference roles, including reverse review/creator/revision links and unchecked terminals. The offline viewer adds a paginated action/operation/reanchor ledger, review and outcome histories, labeled provenance and exact gap excerpts.

The validation boundary now checks complete required reference closures and pending graphs, publishes batch dependencies before consumers, and preserves caller order in returned IDs. Position-level resolution retains useful disjoint parallel observations and marks substantive conflicts only at affected positions. Operation-owned extraction/ancestry caches share deterministic replay and revalidate used objects before successful exit. DOCX policy2 bounds individual XML names/namespaces and aggregate XML/structural metadata; safe current-backend policy1 history retains its representation under hardened admission. Post-rename bundle durability failures identify the published workspace accurately.

| Component | Released in 0.3.0 | Development version on `main` |
| --- | --- | --- |
| Software version | `0.3.0` | `2026.12.30` (unreleased) |
| Record `schema_version` | `0.1` | `0.1` |
| Bundle format | `0.2` | `0.2` |
| Record kinds | 18 | 19, adding `p3if_import` |
| Loopback dashboard authoring | Absent | Present |
| P3IF workbench and citation replay | Absent | Present |
| Inquiry inspection scope labels and coverage rows | Absent | Present, as derived views |

The release uses software version `0.3.0`; bundle format remains `0.2`. The prior 15 persisted kinds retain their fields, defaults and `schema_version: "0.1"` canonical IDs. The three action kinds are additive, bringing the registry to 18 kinds. Parser versions identify their exact backend and extraction policy; a different backend is not silently treated as compatible.

## Available on main

The loopback dashboard provides inquiry discovery, exact source search, corpus space and time, and opt-in authoring. Operators can ingest sources, save exact anchors, declare or expand an inquiry's selected evidence, and retain evidence-backed assessment, review, and re-review histories. [Live workflows](live-authoring.md)

P3IF interchange support adds the nineteenth record kind, `p3if_import`. The workbench projects perspectives, properties, and processes, compares snapshot identities, visualizes declared transitions in 3D, three planar views, and a Table across two ordered stages, and saves reviewable comparative inquiries with exact provenance. The `source-citation` command independently checks any stable declaration in a retained source snapshot. [P3IF workbench](p3if.md)

Runnable benchmarks measure workspace operations, exact P3IF citation replay, and lookup through supplied locations or discovery. The bundled case checks verify exact pointers, spans, and absences. Effects on human review remain an open question. [Evaluation and reproducibility](evaluation.md)

## Next increments

1. Evaluate a local model adapter with bounded schema repair and explicit abstention against expert attribution, scope and evidence judgments. Current automation does not generate assessments.
2. Add OCR, layout-aware PDF interpretation and additional DOCX stories under new explicit parser policies. Current offsets are extracted text offsets, not binary file offsets or visual page coordinates.
3. Add persistent retrieval snapshots and incremental indexes without losing source identity or explicit stale results. Current search is bounded literal scanning; replay caches are finite and owned by individual operations, with no persistent clean-state cache.
4. Extend relation challenge/qualification and human adjudication workflows; an accepted proposal currently retains a review rather than mutating or verifying ontology.
5. Add policy-filtered cloud adapters only after explicit data-class/provider permissions and egress tests.
6. Curate expert annotation benchmarks and evaluate human-authored inquiry/action workflows and discriminating observations. Current proposals, manual outcome records and administrative agendas have no established efficacy. Conduct systematic prior-art mapping before claiming novelty or benefit.
7. Design authenticated collaboration, signatures, retention and regulated-data controls separately. Local hashes and private repositories do not provide those properties.

Each increment must retain the v0.1 identity, provenance and missingness contracts or provide an explicit schema migration. No roadmap item is presented as already functional.
