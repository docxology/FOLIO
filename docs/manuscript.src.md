# FOLIO for Exact Citation and Traceable Review

## Abstract

When a reviewer changes an interpretation, a later reader needs the original passage, the added evidence, and the decision on each version. The Frame-Oriented Library of Inquiry Objects (FOLIO) preserves these links in a local workspace. It binds exact quotations to versioned sources and records which inquiry, assessment, and review used them. A synthetic trial note demonstrates a revision that keeps the original target while adding a qualifying passage. A second example traces a changed declaration in Properties, Processes, and Perspectives Inter-Framework (P3IF) snapshots to its source and review. Over a generated corpus of {{bench.folio.large}} documents, median whole-corpus search with hits took {{bench.folio.large.hit_cold_s}} seconds with FOLIO process caches cleared and {{bench.folio.large.hit_warm_ms}} milliseconds on immediate reuse, with identical results. Exact replay matched all {{bench.replay.checks}} citation checks across {{bench.replay.workspaces}} measured workspaces built from four bundled P3IF pairs. In a separate deterministic reader benchmark, both paths reproduced all {{bench.nav.sides}} requested citation sides. Supplied pointers reduced reader operations from {{bench.nav.fallback.operations}} to {{bench.nav.pointer.operations}} per suite. These timings describe the tested synthetic software workloads.

**Keywords** · exact citation · scholarly annotation · claim and evidence records · provenance · P3IF · reproducibility

**Name.** FOLIO refers here to the Frame-Oriented Library of Inquiry Objects. Two projects share the name. [Library services platform](https://folio.org/about/) · [First-order-logic benchmark](https://aclanthology.org/2024.emnlp-main.1229/)

**Reading paths.** The opening plates explain [the P3IF cube](frontmatter/p3if-cube.md), trace [a graph change to its citations](frontmatter/p3if.md), follow [a revised judgment](frontmatter/inquiry.md), and summarize [replay and performance](frontmatter/verification.md). The article follows a [trial-note revision](#a-trial-note-acquires-a-qualifying-passage) and a [P3IF relationship change](#a04-from-relationship-rewire-to-approval), then reports the [synthetic workloads and citation checks](#6-performance-on-synthetic-workloads).

The [Operator Guide](workflows.md) covers local workflows, and the [Technical Reference](architecture.md) specifies the records and interfaces. The [reproduction chapter](reproducibility.md) contains commands, artifact checks, and build instructions.

**Code and data availability.** The source snapshot contains the software, synthetic inputs, raw benchmark receipts, and figure generators. [FOLIO source for this edition](https://github.com/docxology/FOLIO)

## 1. Evidence behind a revised judgment

### The qualification that changes a review

A trial note reports improvement after treatment. An assessor reads that sentence and records that it leaves natural recovery unmentioned. A reviewer points to a follow-up sentence that names natural recovery as a possible cause and requests a revision. To evaluate the revised wording, a later reader needs to know which sentence the assessor originally judged, which inquiry admitted the follow-up, and which version each decision addressed.

Tracked revisions can preserve each wording change. To recover the basis for that change, a reader also needs the source representation and passages available to each assessor, plus the judgment that each reviewer addressed. Marshall's study of readers' annotations documents varied forms and purposes. FOLIO addresses a specific annotation task within that range by retaining separate records for cited passages, inquiry scope, assessments, and decisions. [Marshall, 1997](https://doi.org/10.1145/263690.263806) · [Worked example](#5-worked-inquiries-in-text-and-p3if)

Readers can agree on the words quoted while making different judgments about them. One reader asks whether a passage names a causal alternative. Another asks what evidence supports that alternative. A reviewer asks how the assessor applied a rubric. Recording the passage, question, frame, and evidence separately lets a reader identify which judgment the reviewer made.

An inquiry records exactly which documents, passages, and frames its author selected. An assessment records whether the author examined a position and what the evidence supported. A correction adds a successor that preserves the earlier interpretation and names the evidence used in the revision. A command line, loopback dashboard, and offline exports expose this history over a filesystem workspace. The project supports local custody, offline reads, and local authoring. Collaboration across replicas, also central to local-first software, remains future work. [Kleppmann et al., 2019](https://doi.org/10.1145/3359591.3359737)

The source check answers what the cited representation contained. Inquiry and assessment records identify which evidence the assessor used. Review history identifies the decision on that assessment. These links let a later reader compare the reasons for the original and revised readings.

### Design contribution and evidence

FOLIO makes that evidence chain inspectable across versions. The trial-note example extends the inquiry while keeping the original target. The P3IF example verifies the values on both sides of a declared graph change before they enter review. The software evaluation measures workload scaling on generated workspaces, checks requested citation sides on bundled cases, and compares a P3IF reader path using supplied locations with a path that discovers those locations. Both paths produce receipts for the same requests. [Record model](#3-source-identity-and-exact-replay) · [Worked inquiries](#5-worked-inquiries-in-text-and-p3if) · [Software evaluation](#6-performance-on-synthetic-workloads)

ScholOnto and discourse graphs represent scholarly claims and relations. Micropublications and nanopublications bind assertions to evidence or provenance. The related-work comparison identifies analogous tasks for recovering evidence, scope, and prior judgments. [Evidence and revision in related systems](#provenance-and-reproducible-workflows) · [Buckingham Shum, Motta, and Domingue, 2000](https://doi.org/10.1007/s007990000034) · [Groth, Gibson, and Velterop, 2010](https://doi.org/10.3233/ISU-2010-0613) · [Clark, Ciccarese, and Goble, 2014](https://doi.org/10.1186/2041-1480-5-28) · [Chan et al., 2024](https://doi.org/10.48550/arXiv.2407.20666)

A retained inquiry helps when the basis for a reading may change or another reviewer needs to reconstruct it. In a systematic review, independent extractors may disagree, and several reports may describe one study. A technical auditor may need to trace a changed JSON declaration to both original snapshots. A methods reviewer may need to preserve competing judgments on one quotation. A conventional versioned citation may suffice for a passage quoted once. A causal question still needs a design and observations suited to the inference. [Worked inquiry](#5-worked-inquiries-in-text-and-p3if) · [Source policies](sources.md) · [Li, Higgins, and Deeks, 2019](https://doi.org/10.1002/9781119536604.ch5)

## 2. Related work on citation and inquiry

### Citation identity and claim support

The W3C Web Annotation Data Model specifies contextual quote selectors and half-open positions in Unicode codepoints. Its selectors address normalized text, for example after processing markup and character entities. FOLIO combines quote and position in an anchor to a declared representation. Its UTF-8 policy preserves the submitted sequence, including CRLF and combining marks. The selectors can therefore address different text streams, and a round trip between them is untested. Robust locations likewise describe an occurrence using redundant cues so a reader can find it after edits. FOLIO replays the original representation and retains any relocation into a changed representation as a separate candidate for review. [W3C Web Annotation, sections 4.2.4–4.2.5](https://www.w3.org/TR/2017/REC-annotation-model-20170223/#text-quote-selector) · [Phelps and Wilensky, 2000](https://doi.org/10.1016/S1389-1286(00)00043-8)

The FORCE11 principles distinguish the cited version or portion from persistence, credit, and access. The Research Data Alliance recommends recovering a dynamic subset by rerunning a timestamped query. FOLIO recovers the selected material from explicit membership in content-addressed inputs. Verifiers check hashes under FOLIO's deterministic serialization, including its final line feed. RFC 6920 supplies the precedent for identifiers bound to content, and RFC 8785 specifies a separate interoperable JSON canonicalization scheme. Access and attribution still depend on custody arrangements. [Data Citation Synthesis Group, 2014](https://doi.org/10.25490/a97f-egyk) · [Rauber, Parsons, and RDA Data Citation WG, 2025](https://doi.org/10.15497/RDA00132) · [IETF RFC 6920](https://www.rfc-editor.org/rfc/rfc6920.html) · [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785.html) · [FOLIO contracts](contracts.md)

Retrieval, identity, and replay answer different questions about a changing resource. Memento defines a way to request earlier Web representations by time and discover available versions through a TimeMap. Locating a prior state can supply an input to citation verification. Kuhn and Dumontier's trusty URIs illustrate how content identity can be defined at the byte level or at an abstract graph level. FOLIO checks exact source bytes and extracted text separately. The P3IF integration also retains a semantic graph digest, so a re-encoding can preserve the graph while changing the transport selected by a citation. [Van de Sompel, Nelson, and Sanderson, 2013](https://www.rfc-editor.org/rfc/rfc7089.html) · [Kuhn and Dumontier, 2014](https://doi.org/10.1007/978-3-319-07443-6_27)

Teufel and colleagues classify reasons for citing a paper, and the Citation Typing Ontology lets an author declare such a relation between two documents. Deciding what one passage supports for one claim requires a separate judgment. Liu and colleagues evaluate whether generated assertions are supported and whether their citations cover the answer. SciFact distinguishes retrieval of a rationale from deciding what it warrants. FOLIO first verifies which words the assessor cited, then keeps the assessor's account of their relevance available for review. The P3IF citation check verifies the identity and boundaries of quotations. Claim support and missed qualifications require separate outcomes. [Teufel, Siddharthan, and Tidhar, 2006](https://aclanthology.org/W06-1613/) · [Shotton, 2010](https://doi.org/10.1186/2041-1480-1-S1-S6) · [Wadden et al., 2020](https://doi.org/10.18653/v1/2020.emnlp-main.609) · [Liu, Zhang, and Liang, 2023](https://aclanthology.org/2023.findings-emnlp.467/)

Greenberg's analysis of a biomedical citation network shows why the evidentiary relation needs its own record. Claims gained authority as citations accumulated, while some citing papers transformed a hypothesis into a fact or omitted contradicting data. Each citation could point to a real paper while the chain still distorted what the cited work showed. FOLIO's exact anchor addresses only the first link of such a chain. The evidence relation, the scoped assessment, and the review record keep the later steps open to inspection, which is where amplification and dropped qualifications occur. [Greenberg, 2009](https://doi.org/10.1136/bmj.b2680)

Baethge and Jergas reviewed {{quotation.studies}} studies of medical literature and estimated a pooled quotation error rate of {{quotation.rate}} (95% CI {{quotation.interval}}), with high heterogeneity. Their outcome asks whether a cited work supports the author's claim. A citing sentence can reproduce a fragment exactly and still misstate its meaning. The estimate motivates a separate outcome for human judgments of support. It describes the reviewed literature. [Baethge and Jergas, 2025](https://doi.org/10.1186/s41073-025-00173-z)

### Alternatives and scholarly disagreement

Design-rationale and discourse systems made contestable positions first-class long before this work. gIBIS represented issues, positions, and arguments as typed hypertext nodes, and ScholOnto applied a claim ontology to research documents. CATMA supports collaborative annotation of literary texts, and its authors connect its design to hermeneutic practice on the project site. FOLIO adds separately authored, replayable evidence and retained successors to that lineage, and it claims no advantage over these tools without a comparison. [Conklin and Begeman, 1988](https://doi.org/10.1145/62266.62278) · [Buckingham Shum, Motta, and Domingue, 2000](https://doi.org/10.1007/s007990000034) · [Gius et al., 2026](https://doi.org/10.5281/zenodo.1470118) · [CATMA theory](https://catma.de/philosophy/theory/)

Chang's active epistemic pluralism motivates maintaining and comparing productive systems of practice. Levins's comparison of differently simplified models gives a concrete reason to retain the assumptions and shared sources behind apparent agreement. Longino's critical social account motivates keeping criticism and its response visible. FOLIO can preserve declared alternatives, dependencies, and review histories. Their scientific value still depends on the quality of participation, evidence, and judgment. Blake's distinction between negation and contrary supplies a separate literary motivation. Formal complements, contraries, disagreement, and scope mismatch have separate meanings in FOLIO. [Chang, 2012](https://doi.org/10.1007/978-94-007-3932-1_5) · [Levins, 1966](https://www.zoology.ubc.ca/let/pdfs/Levins1966.pdf) · [Longino, 2002](https://press.princeton.edu/books/paperback/9780691088761/the-fate-of-knowledge) · [Blake, *Milton*, plate 40, lines 32–36](https://blake.lib.asu.edu/html/milton.html) · [Foundations note](foundations.md)

Empirical studies of natural-language inference have found persistent differences among judgments even after collecting additional ratings and varying available context. These studies motivate retaining disagreement as inspectable data. FOLIO records each assessment and permits a position-level resolution to remain ambiguous. Plank argues that such variation is signal about the task and the annotators, so a reference set should keep contributors' original answers. A resolution is conditional on the selected inquiry, frame, and recorded judgments. It does not estimate a population distribution over interpretations. Documentation of corpus selection, language varieties, discourse setting, and annotators likewise matters because faithful source handling alone cannot repair skewed sampling or an impoverished rubric. [Pavlick and Kwiatkowski, 2019](https://aclanthology.org/Q19-1043/) · [Plank, 2022](https://doi.org/10.18653/v1/2022.emnlp-main.731) · [Bender and Friedman, 2018](https://aclanthology.org/Q18-1041/)

Silberzahn and colleagues gave teams the same dataset and research question. Defensible analytic choices produced divergent estimates and conclusions. That result motivates recording the frame, selection, and reasoning beside an assessment so a reviewer can locate a source of disagreement. It supplies no estimate of variation in FOLIO inquiries. [Silberzahn et al., 2018](https://doi.org/10.1177/2515245917747646)

The criteria for good interpretive work also depend on the analytic tradition. Intercoder agreement suits a fixed coding task. Reflexive thematic analysis treats the researcher's reading as a resource and judges quality differently. A claim that a tool improves scholarly judgment therefore has to name the tradition in which the judgment is assessed. [Braun and Clarke, 2021](https://doi.org/10.1080/14780887.2020.1769238)

### Provenance and reproducible workflows

PROV-DM describes artifacts, the activities that use them, and the agents responsible. PAV adds distinctions among authors, curators, and representation creators. In FOLIO the custodian of a workspace, author of a reading, and reviewer can be different people. A provenance trace follows the stored links. Independently replaying its source checks the evidence those links identify. Nanopublications make small assertions independently citable, and RO-Crate wraps research artifacts with machine-readable context. FAIR principles address the broader work of making such artifacts findable, accessible, interoperable, and reusable. FOLIO verifies dependencies of an inquiry within a local workspace. A deposit still needs explicit packaging, access, and stewardship arrangements. [W3C PROV-DM](https://www.w3.org/TR/2013/REC-prov-dm-20130430/) · [Ciccarese et al., 2013](https://doi.org/10.1186/2041-1480-4-37) · [Groth, Gibson, and Velterop, 2010](https://doi.org/10.3233/ISU-2010-0613) · [Soiland-Reyes et al., 2022](https://doi.org/10.3233/DS-210053) · [Wilkinson et al., 2016](https://doi.org/10.1038/sdata.2016.18)

BagIt illustrates a separate layer of verification. A payload manifest can establish complete transfer and checksum agreement without specifying the internal meaning of the payload. A valid package could contain several document versions and several assessments. An inquiry still needs exact links identifying which version and judgment each review used. Conversely, a resolved inquiry can refer to material that its distribution terms prevent a reader from sharing. A portable, reusable release needs package integrity, explicit scholarly dependencies, and a documented access policy. [Kunze et al., 2018](https://www.rfc-editor.org/rfc/rfc8493.html) · [Workspace verification and portability](workflows.md)

The FAIR principles for research software ask for identifiers that distinguish versions and for detailed provenance. A commit identifies the software revision a reader should inspect. Checking a quoted occurrence additionally requires the retained source, parser identity, and extraction policy that produced the addressed text. The study artifact and the workspace therefore have separate inventories and access conditions. [FAIR4RS principles](https://doi.org/10.15497/RDA00068) · [Barker et al., 2022](https://doi.org/10.1038/s41597-022-01710-x) · [Artifact and access register](reproducibility.md#artifact-and-access-register)

Workflowr couples a readable computational narrative with version control and reproducibility checks. Whole Tale brings code, data, and an execution environment together for rerunning an analysis. These systems provide precedents for packaging an executable account. The FOLIO supplement gives the instructions for rerunning the synthetic workloads, checking exact receipts, and recovering the versions used for an assessment. [Blischak, Carbonetto, and Stephens, 2019](https://doi.org/10.12688/f1000research.20843.1) · [Brinckman et al., 2019](https://doi.org/10.1016/j.future.2017.12.029) · [Reproduction chapter](reproducibility.md)

The comparison tasks below identify analogous operations and the information a reviewer would need to recover in each. Testing interchange would require a working translation or export. Estimating relative performance would require evaluation against a named comparator.

| Precedent | Established operation | Comparison to run in FOLIO |
| --- | --- | --- |
| Robust locations; Web Annotation | Describe an occurrence by location, quotation, or context, and address later changes to the source | Hold the old bytes fixed during replay. After an edit, propose a relocation, select a candidate explicitly, and keep both anchor identities. |
| Micropublications; nanopublications | Represent a claim with its evidentiary or provenance context as a citable structured object | Follow a decision to one assessment, its admitted evidence, and the parser-bound span. Show what a projection to a simpler assertion loses. |
| gIBIS; ScholOnto; discourse graphs | Model contestable discourse as typed questions, positions, claims, and reasons | Follow one dispute through an expanded scope and two review decisions, and count the authoring steps needed to keep that history. |
| INCEpTION | Create and curate structured annotations, with optional machine assistance | Configure a span or adjudication task as a comparator, and document which judgments, evidence, and predecessor IDs each workflow can recover. |
| Workflowr; Whole Tale | Pair a research narrative with rerunnable computation and provenance | Rerun a bundled case from the cited revision, then inspect whether the retained sources, scope, and decision suffice to reconstruct an interpretation. |
| CATMA; Marshall's annotation study | Support or document plural readings and varied uses of annotation | Prepare a personal reading for another reviewer, then recover both competing readings and the decision on one of them. |
| PAV; PROV | Represent version relationships, activities, and responsible roles | Map a reviewed assessment predecessor and its recorded reviewer to a candidate export, and flag the admission decision and scope projection if the crosswalk drops them. |
| SciFact; Context24 | Locate rationales or grounding context for scientific claims | Score exact occurrence, claim support, and missing qualifications independently. A correctly refused figure-only item is an extraction-coverage result. |

[Klie et al., 2018](https://aclanthology.org/C18-2002/) · [Chan et al., 2024, Context24](https://aclanthology.org/2024.sdp-1.3/) · [Clark, Ciccarese, and Goble, 2014](https://doi.org/10.1186/2041-1480-5-28)

## 3. Source identity and exact replay

### Source representations and record identity

Stand-off annotation is the established pattern behind this layout. Bird and Liberman's annotation graphs let several descriptions refer to one underlying signal by position. In FOLIO the signal is a particular extraction: the document's digests, its parser, and a half-open codepoint interval identify exactly which text an anchor describes. [Bird and Liberman, 2001](https://doi.org/10.1016/S0167-6393(00)00068-6)

![Arrows show dependencies between retained records. The top row follows the source bytes and extracted text to a document and its exact quotation anchor. The inquiry row links selected sources and frames to a judgment and its attributed review successors. The command line, dashboard, and offline viewer read those retained records.](figures/architecture.png)

| Record | What it binds |
| --- | --- |
| Document and structural map | Original source digest, extracted text digest, parser provenance, retained locators, and unavailable regions |
| Anchor | Document representation, half-open Unicode range, literal quote, and prefix and suffix context |
| Inquiry | Question, scope, rationale, and exact document, anchor, and frame memberships |
| Frame and configuration | Defined positions, applicability, scoped relations, and explicit composition constraints |
| Claim and evidence | Speaker and claim type, exact citation where available, and an attributed relation to the claim |
| Run and assessment | Exact inputs, assessor and execution provenance, frame and rubric, position observations, and review state |
| Action, decision, and outcome | Proposed observation, alternatives, falsification conditions, reviews, and evidence-linked outcomes |

The workspace stores source bytes, extracted text, and records in separate content-addressed areas. Record IDs are SHA-256 hashes of the project-defined deterministic serialization of typed records. A document binds the digest of its original bytes to the digest of its extracted UTF-8 text and parser provenance. A revision can name a predecessor and receives its own identity. Source paths and import timestamps do not determine file content identity. [Data contracts](contracts.md)

One representation carries several identifiers, and each has its own hash input.

| Identifier | Hash input | What it can and cannot distinguish |
| --- | --- | --- |
| Raw-source digest | The submitted bytes | Changes with any byte, including a re-encoding or new line endings |
| Extracted-text digest | The UTF-8 serialization of the extracted text | Changes when the extraction changes. Two parsers that extract the same text share it. |
| Document ID | The deterministic serialization of the typed record that binds both digests, the parser provenance, and any predecessor | Differs for another parser or policy version over identical bytes and text |
| Canonical graph digest (P3IF) | The interchange after its specified normalization, which sorts object keys and the declaration collections | Survives an array reorder or re-encoding. It covers declared metadata and establishes neither general semantic equivalence nor graph isomorphism. |

None of these digests identifies an occurrence. Two identical phrases in one document share every digest and differ only in their stored intervals. [Data contracts](contracts.md) · [Source identity checks](reproducibility.md#prepare-a-clean-folio-checkout)

This separates deduplication from revision history. Two references can point to one record with identical canonical content. A successor has its own ID and names its predecessor. The two records can therefore agree on some inputs and differ on a reviewed claim without requiring a second copy of an unchanged source. Readers following the history can recover both the earlier assertion and the scope under which the successor was authored.

### Replay outcomes and verified reuse

To verify an anchor with range `[i, j)`, FOLIO replays the recorded extraction and compares the stored quote with the Unicode codepoint slice starting at `i` and ending before `j`. It checks the required context and provenance and revalidates the used objects before success. Structural locators, such as a DOCX paragraph or a PDF page, direct the reader to the supported extraction path. [Source policies](sources.md)

The hashes of the original bytes and extracted UTF-8 text identify the representation under the recorded parser and configuration. The verified interval identifies the occurrence, even when quoted words repeat. Byte offsets in JSON and codepoint offsets in text can therefore differ. Unicode normalization can change a codepoint sequence without changing its appearance. The `folio.utf8` policy preserves the ingested sequence. In Buneman, Khanna, and Tan's terminology, the anchor supplies where-provenance. The evidence relation says how the reader related it to the claim. [Unicode Standard Annex #15, revision 58](https://www.unicode.org/reports/tr15/tr15-58.html) · [Buneman, Khanna, and Tan, 2001](https://doi.org/10.1007/3-540-44503-X_20)

After verifying a P3IF snapshot, the checker can return **verified absence** as `span: null` if the requested declaration kind contains no matching stable ID. This is a closed-world verdict over the validated collection. Verified removal in an ordered comparison requires a present declaration in the baseline and a verified absence in the comparison. Unavailable material and replay mismatches leave the lookup unresolved. [Source policies](sources.md) · [Reiter, 1978](https://doi.org/10.1007/978-1-4684-3384-5_3) · [P3IF citation replay](p3if.md#verify-citations-from-a-retained-snapshot)

Source replay, assessment status, and relationship score are independent. The first identifies what the checker could establish about retained material. The second records work on a frame position. The third records a producer's declared value. A null score and a verified absent declaration therefore have different subjects. [Assessment contracts](contracts.md#assessments-and-policies) · [P3IF exact citations](contracts.md#p3if-exact-citations)

![Each column classifies a different object. Source replay concerns one requested citation side, and verified absence requires a checked snapshot with no matching declaration. An assessor can leave a position unassessed, mark it unobserved in scope, or explicitly abstain. The score column distinguishes omission, explicit null, and reported zero.](figures/evidence-states.png)

The results below describe separate checks on a source, search, or submission.

| Outcome | What was established |
| --- | --- |
| Verified presence | Bytes, declared extraction, and quotation agree at the stored location. This is the reference outcome. |
| Verified absence | The validated collection for one kind contains no declaration with the stable ID |
| Unavailable material | The source or its recorded parser could not be read, so nothing was established |
| Failed replay (mismatch) | Retained evidence is inconsistent, so nothing was established |
| Incomplete search | A bounded scan stopped early. The result reports how many documents it checked. |
| Missing or malformed answer | A scoring outcome about a submission. It says nothing about the source. |

The same verification boundary governs reuse. FOLIO can reuse a parsed record while its file version stays unchanged. A corpus projection has a generation keyed by the retained record IDs. A reusable extraction requires the same source hash, text hash, and full parser provenance. The operation re-hashes both stored objects and checks the availability of the named parser before using it. Completed scans of the same verified scope return the same result after a cache clear. Deadline-limited scans can cover a different number of documents when repeated, so the result reports the checked count and whether the scope completed. [Source contracts](contracts.md#source-and-anchor) · [Live workspace](live.md#search-and-follow-provenance)

Literal search follows the same rule. An index over the codepoint trigrams of a digest-verified extraction can rule out a document that lacks one of the query's three-codepoint substrings. It cannot report a hit. Every reported occurrence comes from an exact, case-sensitive match in the verified text and keeps its half-open codepoint range for replay. This is the familiar inverted-file pattern of filtering candidates before a full check. The candidate filter changes the cost of a search, and replay still governs what counts as evidence. [Zobel and Moffat, 2006](https://doi.org/10.1145/1132956.1132959)

## 4. Scoped judgments and review lineage

### Inquiry membership and attributed claims

An inquiry fixes the scope of assessment through exact membership in documents, anchors, and frames. A source checker can verify a representation held in the workspace. The inquiry identifies which of that material is admitted for judgment. The same verified passage can support assessments in several inquiries if their memberships and admission rules permit it. [Record contracts](contracts.md)

A claim attributes a statement to a speaker, including an unknown speaker where appropriate. An evidence relation marks an anchor as supporting, challenging, mixed, or contextual for that claim. FOLIO ties that relation to a parser-bound quotation, and assessment admission checks its use under the selected inquiry and frame. Another reader can dispute the quotation boundary, attribution, evidence relation, or frame separately.

### Assessment states and witness passages

An assessment names an anchor, frame, and rubric. It can record a position's observation state, stance, engagement, evidence, expressed uncertainty, and assessor confidence. Applicability describes whether the frame bears on the material. `not_observed` records the outcome of examining material for a position. `not_assessed` records the absence of an assessment. `not_applicable`, `abstained`, and `conflicting` supply other distinct outcomes. Keeping these states distinct protects an inquiry from treating missing work as evidence against a position.

Inquiry reports count selected anchor and position combinations within the declared frame. Parallel judgments can cover different positions. Conflicting substantive judgments can make one current position ambiguous while other results remain usable. The reporting logic keeps citation eligibility, revision freshness, observation state, and review disposition separate. Overlapping positions use per-position coverage. Normalized attention shares require a frame with explicitly exclusive and exhaustive categories. An editorial target records an intention and names an authority and rationale. Repeated uses of one source count as repeated uses, with no implication of independent corroboration. [Data and interpretation contracts](contracts.md)

An assessment targets one anchor and may cite other anchors as evidence. The question “is natural recovery observed for this passage?” can therefore mean three different things, and the source text can answer each differently.

| Predicate | Where FOLIO records it |
| --- | --- |
| The target passage itself contains the statement | A literal occurrence can be checked inside the anchor's interval. Deciding whether the passage expresses the statement requires an interpretation of the verified quotation. |
| Some passage admitted by the authoring inquiry expresses the statement | The assessment may cite another anchor as a witness. The report identifies the witness and the recorded authoring inquiry. |
| A further inference holds, such as a cause | Document the inference as a separate claim with evidence appropriate to it. |

A coverage cell resolves the current assessments of a **selected target anchor** under one frame position. An `observed` cell records the judgment for that target, which can draw on a witness passage. A witness's own cell lists the targets whose current judgment cites it and preserves its own assessment status, such as `no_assessment`. Per-passage coverage identifies the selected passages credited with carrying the observation. It counts a passage observed on its own words or cited as a non-challenging witness for another target's current observed judgment. A target judged observed only through another passage reads `via_witness` and is excluded from that view's denominator. A cited passage with its own `not_observed` judgment is counted as conflicting, while existing conflict or ambiguity remains visible. These rows record the assessor's attribution to each passage alongside any assessment of that passage itself.

Reports also project an assessment into every inquiry that selects its target anchor and frame. An inquiry's membership is immutable, so an earlier inquiry never gains the passage that a successor added. Inspecting the earlier inquiry after a later revision still shows the revised judgment, because the target and frame match. Inquiry inspection labels that case. Each cell names its current assessment and gives every displayed assessment a scope entry: the inquiry recorded at authoring, a projection of `authored_here`, `projected`, or `origin_unknown`, the witness anchors, and any witness outside the viewed selection. An assessment whose run names no inquiry is reported as `origin_unknown` and is never credited to the viewed inquiry. An as-of-time report, which would show an inquiry as it stood at an earlier evaluation generation, is outside this release. [Unit of a coverage cell](contracts.md#unit-of-a-coverage-cell) · [What each inquiry shows after the approval](#the-updated-judgment-in-two-inquiry-scopes)

### Counting assessed targets and witness passages

For a position with an available coverage value, the denominator is the number of applicable, resolved current anchors assessed for that position and the numerator counts anchors marked observed. An eligible conflicting observation suppresses the coverage value for that position. Prior, ambiguous, unassessed, inapplicable, or abstained work still has its own place in the report. Attention shares impose a stronger condition in addition to the frame declaration. Each included anchor must have exactly one observed position and a completed observed or not-observed judgment for every position. A declared editorial target supplies neither an empirical reference frequency nor a sampling weight. Keep the numerator, denominator, exclusions, and the rationale visible before comparing values across inquiries.

Inquiry inspection prints those quantities in one coverage row per position. Take five selected anchors. Two are observed, one is examined and not observed, one is unassessed, and one is inapplicable. Three anchors contribute, the row reads {{example.numerator}} of {{example.denominator}}, and the two exclusions are counted by status. Two further cases show the difference between an authored status and a computed one. A `conflicting` state is authored inside one assessment. It contributes to the denominator and withholds the ratio for that position. An `ambiguous` status is computed when parallel current assessments disagree, and it excludes the anchor. A position with no contributing anchor has a zero denominator, and its coverage is reported as undefined. [Inquiry scope checks](reproducibility.md#prepare-a-clean-folio-checkout)

Assessor confidence is an optional judgment on a zero-to-one scale. The numerical range provides no calibration evidence. Expressed uncertainty describes the source or recorded judgment and has its own field. A probabilistic interpretation of confidence would need a defined event, a reference outcome, repeated observations, and a proper scoring rule. This manuscript measures exact match and navigation effort. [Gneiting and Raftery, 2007](https://doi.org/10.1198/016214506000001437)

### Assessment successors and review decisions

A dashboard review retains a successor assessment that carries its predecessor's interpretation, run, and citations, plus an attributed decision, time, and note. A review of an assessment is therefore a **reviewed Assessment successor**. The registry of {{registry.kinds}} record kinds holds no standalone assessment-review kind. A review of an inquiry action, by contrast, is stored as its own `inquiry_action_review` record. The figures label the two decisions in the worked example R1 and R2 for teaching, and each is a reviewed successor of the assessment it names. After **Changes requested**, the operator can publish another assessment of the same target and frame. If the response requires another passage, an inquiry successor can first select its anchor. The revised assessment binds a new run, rationale, and evidence to the inquiry and starts unreviewed. A later review records a decision on that revision. Cooperating dashboard publishers serialize admission and reject a competing stale write. The retained chain exposes both the initial assessment and each decision.

Publication verifies citations against the exact inquiry used for the write. Later reports may display the assessment in other inquiries with matching target and frame memberships, while retaining the original scope. Dashboard revision accepts the originating inquiry or a descendant retaining the target and frame. A new review uses the inquiry under which the revised assessment was authored. The reviewer name is an attribution recorded at entry. Distinct names and UTC times establish separate entries in the workflow. Reviewer independence needs its own procedure and is not shown by the record. [Live assessment workflow](live-authoring.md#add-evidence-and-respond-to-changes-requested)

Keeping decisions tied to one version has a practical consequence for correction. Approval of a prior assessment cannot substitute for reviewing a revised assessment whose rationale or evidence changed. A new decision can use the published successor's own citations and the retained reasons for requesting the change. The older decisions remain useful for understanding how the interpretation developed.

## 5. Worked inquiries in text and P3IF

The trial-note case extends the inquiry with a passage that qualifies the original reading. The structured case follows a changed declaration between P3IF snapshots. Both trace the reviewer’s decision to the specific assessment and its original evidence.

### A trial note acquires a qualifying passage

The editorial question is **Does the retained material name natural recovery as a possibility?** A synthetic trial note contains a target passage q1 and a follow-up q2. I1 initially selects q1 under a frame whose alternatives can coexist. Assessment A1 records `not_observed` for natural recovery within that selection. Review R1 requests that the follow-up be considered.

The operator verifies q2 and adds it to successor inquiry I2. A revised assessment A2 keeps q1 and the frame, citing q2 as a contextual witness. The simulated reviewer approves the qualified reading in R2. The resulting summary is “The note reports improvement after treatment, and the follow-up names natural recovery as a possible cause.” This wording identifies the passage that names the alternative and leaves the cause unresolved.

![Half-open Unicode codepoint ranges locate q1 and q2 in a synthetic trial note. Both assessments target q1, which reports improvement after treatment. The revised assessment cites q2 for the possibility of natural recovery. The simulated reviewer requests the follow-up and then approves the qualified wording. The cause remains unresolved.](figures/worked-inquiry.png)

The question asked of q1 separates into the three predicates of [the unit of an observation](#assessment-states-and-witness-passages), and the text answers each differently.

| Predicate | I1 selects q1 | I2 selects q1 and q2 |
| --- | --- | --- |
| Does q1 itself mention natural recovery? | No | No. Membership cannot change the literal contents of q1. |
| Does any selected passage mention it? | No passage in the selection does | Yes, q2 does |
| Did natural recovery cause the improvement? | Unresolved | Unresolved. The note attributes a possibility. |

The source check locates each statement. Inferring “because of treatment” from “after treatment” would require evidence about outcomes under relevant alternatives, such as what would happen without treatment under specified conditions. The quotations supply a report and a possibility. The retained review makes it possible to see where the wording preserves that distinction. [Holland, 1986](https://doi.org/10.1080/01621459.1986.10478354)

![The top row shows how the synthetic trial-note inquiry expands. I1 selects q1 at `[{{span.q1_start}}, {{span.q1_end}})`, and I2 adds q2 at `[{{span.q2_start}}, {{span.q2_end}})` in half-open Unicode codepoint coordinates. The lower arrows follow the assessment successors. R1 requests changes to A1, A2 starts unreviewed, and R2 records its approval. Both decisions retain their own UTC times.](figures/assessment-lineage.png)

### The updated judgment in two inquiry scopes

The receipt reopens both inquiries after R2. Both show the verified, approved judgment of q1, authored under I2 with q2 as contextual evidence. Their scope reports differ because their selected anchors differ. I1 still selects only q1.

| Reported field | Viewing I1 | Viewing I2 |
| --- | --- | --- |
| Selected anchors | q1 | q1 and q2 |
| Scope label for R2 | `projected` | `authored_here` |
| Witness outside selection | q2 | None |
| Per-passage status of q1 | `via_witness` | `via_witness` |
| Status of q2 | Outside selection | `no_assessment` in its own cell, credited as q1's witness |
| Target coverage | {{scope.numerator}} of {{scope.denominator}}, with {{scope.i1_selected}} anchor selected | {{scope.numerator}} of {{scope.denominator}}, with {{scope.i2_selected}} anchors selected and {{scope.i2_excluded}} excluded as `no_assessment` |
| Per-passage coverage | Undefined because the selected span has no direct observation and q2 lies outside the selection | {{passage.numerator}} of {{passage.denominator}} because q2 carries the observation and q1 is excluded as `via_witness` |

![The columns show what each synthetic trial-note inquiry reports after approval. Both display the approved judgment of q1 and count {{scope.numerator}} of {{scope.denominator}} targets covered. I1 shows the approval as projected and keeps q2 outside its selection. I2 records it as authored there and credits q2 in passage coverage.](figures/scope-projection.png)

The target count follows the approved judgment of q1 in both reports. The passage count follows where the wording occurs. It has no qualifying selected passage in I1, and it counts q2 in I2. The witness can carry the observation while its own target cell remains unassessed.

The executable example verifies both quotations, the preserved target and frame, and the decision recorded on the revised judgment. Its receipt shows both inquiry scopes. [Replay the worked inquiry](reproducibility.md#replay-the-worked-inquiry)

R2 approves the wording of A2 under the expanded scope. I1 and R1 remain available for a reader to recover the evidence and reasoning that preceded the revision.

### From P3IF declarations to exact citations

P3IF is the **Properties, Processes, and Perspectives Inter-Framework**. Wilkinson, Cordes, David, and Friedman (2023) proposed the framework in a preprint on relating requirements across frameworks and organizational viewpoints. The later interchange software supplies the JSON declarations and stable IDs used in this article. A deterministic reader comparison checks citation receipts and work with supplied locations and with discovery. The framework’s theoretical claims and the validity of a producer’s relationships require separate evidence. A property describes a characteristic, a process describes an activity, and a perspective represents a viewpoint. For example, a repository framework could connect the property *completeness* with the process *intake review* and the perspective *archivist*. A producer supplies those entities and their stable IDs. A relationship names endpoints on two or three axes. The relationship records a declaration by that producer, whose authority and supporting evidence can be investigated separately. [Wilkinson et al., 2023](https://doi.org/10.5281/zenodo.10034511) · [P3IF overview](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/README.md) · [Interchange v1](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/docs/interchange.md)

Given one validated JSON snapshot, P3IF can report linked and unlinked entities, distinct declared coordinates, and score presence. Multiple relationships can occupy the same coordinate. Pair and triple coverage come from their respective declarations. Missing scores remain unknown, and zero is a reported value. An unoccupied coordinate describes the supplied graph, and its analytical importance depends on the inquiry. Given two snapshots with the same framework ID, P3IF reports added, removed, and modified IDs. It flags a changed relationship endpoint as a rewire. The audit distinguishes identical bytes, re-encoding, and declared change. The transition supplies the categorical endpoints by stage for a viewer. [P3IF methods](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/docs/manuscript/METHODS.md)

FOLIO retains the original UTF-8 bytes and parser provenance with the canonical graph digest. Each nonempty P3IF axis becomes an overlapping FOLIO frame that an author can select for an inquiry. The operator can choose a changed declaration, replay each present source value, and select the verified anchors for a scoped assessment. A reviewer can inspect exactly which declaration and version the assessment cites, request a correction, and review a successor without losing the earlier judgment. The author and reviewer are recorded on their separate judgments. [FOLIO workbench](p3if.md) · [Assessment and review](#4-scoped-judgments-and-review-lineage)

![The boxes trace a declared P3IF relationship from stable graph IDs through an exact source proof to a FOLIO inquiry. The proof binds the pointer, span, and quotation digest to the original snapshot. FOLIO retains the verified anchor and records which inquiry, frame, assessment, and review use it.](figures/p3if-folio-boundary.png)

Comparison matches declarations by type and stable ID within an ordered pair of retained snapshots. A JSON Pointer addresses one value within one JSON document, so it can move when an array is reordered. For every present side, the citation carries the source SHA-256, JSON Pointer, half-open Unicode codepoint and UTF-8 byte ranges, and SHA-256 of the complete original quotation. Native anchor retention binds the same quotation to a verified FOLIO document. A null span records verified absence of the requested declaration on that side. A source that is unavailable or fails replay yields an error and supplies no absence verdict. [IETF RFC 6901](https://www.rfc-editor.org/rfc/rfc6901.html) · [Exact change provenance](p3if.md#explore-a-transition-and-cite-a-change)

An edit-script method can describe how to transform one parsed hierarchy into another, for example by minimizing a chosen edit cost. P3IF instead supplies declared IDs for the objects being compared, so identity is an assumption supplied by the producer and not a result inferred from the files. That contract lets an operator distinguish relocation of a same-ID value from replacement by a different ID that shares a label. A transport can change its bytes or pointer positions while preserving the graph. A stable relationship ID can also survive a semantic rewire. FOLIO therefore uses declared identity for comparison and snapshot-specific location for citation. [Chawathe et al., 1996](https://doi.org/10.1145/233269.233366)

![The panels replay the declaration for property `p` in synthetic UTF-8 JSON snapshots. Before locates `/properties/0` with half-open Unicode codepoint and byte intervals. The preceding `π` shifts the byte coordinates relative to the codepoints. After reports an explicit null span bound to the verified source digest.](figures/provenance-replay.png)

### Categorical views of ordered snapshots

The 3D view places Property, Process, and Perspective IDs on categorical axes. The sorted union of IDs fixes their positions across the selected baseline and comparison. Before and After indicate snapshot order. Individual declarations may carry dates or validity periods, and the separate Recorded time strip shows UTC events for FOLIO runs, reviews, actions, and outcomes. The stage selector itself encodes neither elapsed time nor the strength of a change. A relationship can remain present with one endpoint unspecified. Verified absence records a null span after the check succeeds. [Coordinate transition method](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/docs/manuscript/METHODS.md#coordinate-transitions)

![The rows pair the categorical endpoint IDs of synthetic relationship `R17` across ordered snapshots. The Property and Process rows show changed IDs, and the Perspective row retains its ID. Before and After indicate comparison order. The arrows express which endpoints correspond across the snapshots.](figures/ordinal-transition.png)

The planar views project the same coordinates onto pairs of axes, and the table lists the current change page. A nominal ID can occupy a stable display rank without implying a metric distance, as Stevens's distinction among scale types clarifies. The workbench places missing endpoints on an unspecified base plane or line and keeps their rows in the table. Following a citation opens the snapshot role and exact value. That role remains visible during provenance inspection, including when one source is shared by both stages. [Stevens, 1946](https://doi.org/10.1126/science.103.2684.677) · [Explore a transition](p3if.md#explore-a-transition-and-cite-a-change)

Keyboard controls step through plotted marks, select a focused mark, and manipulate the 3D view. Reduced-motion settings replace animated stage changes with immediate changes. These controls address WCAG 2.2 success criteria 2.1.1 Keyboard and 2.3.3 Animation from Interactions. Assistive technologies were outside the reported evaluation. [WCAG 2.2, 5 October 2023, 2.1.1 Keyboard](https://www.w3.org/TR/2023/REC-WCAG22-20231005/#keyboard) · [2.3.3 Animation from Interactions](https://www.w3.org/TR/2023/REC-WCAG22-20231005/#animation-from-interactions)

The views support overview and details on demand in Shneiderman's taxonomy. A plotted event provides a way to find a candidate declaration. Replay checks that declaration against its retained source. Under Munzner's nested model, the navigation task and the choice of visual encoding warrant separate evaluation. The paired reader benchmark measures the work of location and discovery. Assessing the FOLIO table, planar projections, and 3D view would require a separate interaction study with tasks for accuracy, elapsed time, and error recovery. [Shneiderman, 1996](https://doi.org/10.1109/VL.1996.545307) · [Munzner, 2009](https://doi.org/10.1109/TVCG.2009.111)

### A04 from relationship rewire to approval

In the bundled ScienceResearch case A04, both snapshots contain a property labelled **Research Commercialization**. The property has a different ID in each snapshot. The relationship whose ID starts with `9facc6b7` keeps its own ID and changes its property endpoint. Its Process remains *Research Policy Development* and its Perspective remains *Interdisciplinary Collaborator*. [Bundled A04 case and expected events](../tests/fixtures/p3if-public/case-manifest.json)

![The synthetic ScienceResearch pair A04 rewires a stable relationship to a different Property ID with the same label. The old and new Properties appear at `/properties/15` in Before and `/properties/0` in After. Each has a verified null span in the opposite snapshot. The relationship appears at `/relationships/42` and `/relationships/28` with the same Process and Perspective.](figures/p3if-snapshot-delta.png)

The case also reverses the Property and Relationship arrays and serializes the comparison file with CRLF line endings. Matching by label would miss the replacement, and matching by pointer would conflate relocation with a change in declaration. Matching by stable ID identifies a removal, an addition, and the rewire. Replay then locates each present value under its own snapshot.

| Declared change | Before source replay | After source replay |
| --- | --- | --- |
| Removed property ID | `/properties/15` | Verified absence |
| Added property ID with the same label | Verified absence | `/properties/0` |
| Retained relationship ID, rewired | `/relationships/42` | `/relationships/28` |

For the relationship, the Before citation selects codepoints `[37267, 37560)` and UTF-8 bytes `[37295, 37588)`. The After citation selects codepoints `[34372, 34701)` and bytes `[34410, 34739)`. These half-open ranges address the complete JSON value in each source. A reader can verify the raw source and quotation hashes, then compare the selected declarations. FOLIO can retain each present quotation as a native anchor. The removed property has a Before quotation and a verified absence in the bound After source, represented by a null span. [Bundled citation checks](../tests/fixtures/p3if-public/case-manifest.json) · [FOLIO replay procedure](reproducibility.md#replay-the-public-p3if-cases)

![Synthetic pair A04 supplies the Before and After relationship quotations. The panels show verification of both quotation hashes, selection of the resulting anchors and frame, and recording of the simulated approval. The approved claim is that a relationship with the same ID points to a different Property with the same label.](figures/p3if-inquiry-handoff.png)

The simulated approval concerns this wording. “The same relationship ID changes its property endpoint. The process and perspective endpoints stay fixed in the supplied pair.” The source comparison supplies evidence for that claim about declarations. Judging the change's effect on commercialization would require other evidence.

A comparative inquiry audit treats the saved comparison reference as a locator. It independently resolves the declared event from the retained inputs, checks quotation locations against the selected anchors, and inspects the citation roles of matching current assessments. Passing replay establishes the required links for that event and scope. The assessor's stance and the reviewer's decision remain separately attributed. [Comparative inquiry audit](p3if.md#audit-a-comparative-inquiry)

The executable handoff verifies all declared changes and retains the two relationship quotations as native inquiry anchors. The final audit replays those citations and identifies the assessment carrying the simulated approval. [Replay the public P3IF cases](reproducibility.md#replay-the-public-p3if-cases)

The comparison audit verifies the handoff from a declared change to the exact cited evidence in its inquiry. [P3IF methods](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/docs/manuscript/METHODS.md) · [FOLIO audit](p3if.md#audit-a-comparative-inquiry)

### An evidence chain shared by both cases

Both demonstrations begin with verifiable source locations and end with an attributed decision. The A04 inquiry cites the relationship before and after the rewire. The trial-note inquiry retains anchors q1 `[{{span.q1_start}}, {{span.q1_end}})` and q2 `[{{span.q2_start}}, {{span.q2_end}})` in one source. Its successor selects q2 while retaining q1 as the assessment target. [A04 handoff](#a04-from-relationship-rewire-to-approval) · [Worked inquiry](#a-trial-note-acquires-a-qualifying-passage)

Before and After order the selected P3IF snapshots. Recorded UTC times order events in the FOLIO workspace. The simulated reviewers demonstrate a reproducible connection between evidence and a decision. Assessing decision quality requires a separate study. [Evaluation design](evaluation.md#design-a-human-comparison)

![The columns compare two synthetic inquiries and their simulated decisions. A04 cites both snapshot versions of one declared relationship. The trial-note revision cites q2 while still assessing q1. Before and After give snapshot order. Recorded UTC times give the timing of FOLIO runs and decisions.](figures/teaching-thread.png)

## 6. Performance on synthetic workloads

The evaluation measures FOLIO on generated local workspaces, checks exact P3IF replay, and isolates a citation-navigation optimization. All runs use synthetic inputs and the current software checkout. The benchmark checks each measured result. The author maintains both FOLIO and P3IF. [Benchmark methods](evaluation.md#current-benchmark-methods) · [Run the benchmarks](reproducibility.md#run-the-current-benchmarks)

### Local workspace scaling

The same generated corpus supplies workspaces with {{bench.folio.small}}, {{bench.folio.medium}}, and {{bench.folio.large}} documents, balanced among plain text, Markdown, DOCX, and PDF. A constant inquiry selects {{bench.folio.scope}} anchors. The whole-corpus searches use a query with known hits and a query with no hits. Citation replay resolves an exact PDF passage. Each timing series has {{bench.folio.samples}} observations.

The first observation in each live read pair starts with FOLIO process caches cleared. The next observation immediately reuses them. The operating-system page cache stays in use. Each whole-corpus search includes every public API call needed to traverse the corpus. Large cold searches follow document continuations at the ordinary scan deadline. Both cache conditions must verify the complete corpus and return identical hits. Workspace verification checks the complete retained graph. Inquiry inspection and viewer export use the constant selection. Timing includes parser subprocesses. Input generation and benchmark checks sit outside the timed interval. [Workspace receipt and environment](benchmark-data/folio.json)

| Measured operation | {{bench.folio.small}} documents | {{bench.folio.medium}} documents | {{bench.folio.large}} documents |
| --- | ---: | ---: | ---: |
| Search with hits, process caches cleared | {{bench.folio.80.live_search_hit.cold}} | {{bench.folio.240.live_search_hit.cold}} | {{bench.folio.480.live_search_hit.cold}} |
| Search with hits, same-process reuse | {{bench.folio.80.live_search_hit.warm}} | {{bench.folio.240.live_search_hit.warm}} | {{bench.folio.480.live_search_hit.warm}} |
| Search without hits, process caches cleared | {{bench.folio.80.live_search_miss.cold}} | {{bench.folio.240.live_search_miss.cold}} | {{bench.folio.480.live_search_miss.cold}} |
| Search without hits, same-process reuse | {{bench.folio.80.live_search_miss.warm}} | {{bench.folio.240.live_search_miss.warm}} | {{bench.folio.480.live_search_miss.warm}} |
| PDF citation replay, process caches cleared | {{bench.folio.80.live_anchor_replay.cold}} | {{bench.folio.240.live_anchor_replay.cold}} | {{bench.folio.480.live_anchor_replay.cold}} |
| PDF citation replay, same-process reuse | {{bench.folio.80.live_anchor_replay.warm}} | {{bench.folio.240.live_anchor_replay.warm}} | {{bench.folio.480.live_anchor_replay.warm}} |
| Inspect selected inquiry | {{bench.folio.80.inquiry_inspect.uncached}} | {{bench.folio.240.inquiry_inspect.uncached}} | {{bench.folio.480.inquiry_inspect.uncached}} |
| Verify workspace | {{bench.folio.80.workspace_verify.uncached}} | {{bench.folio.240.workspace_verify.uncached}} | {{bench.folio.480.workspace_verify.uncached}} |
| Export inquiry viewer | {{bench.folio.80.offline_render.uncached}} | {{bench.folio.240.offline_render.uncached}} | {{bench.folio.480.offline_render.uncached}} |

Each cell reports median and empirical upper-tail latency in milliseconds, separated by a slash. The upper-tail value is the nearest-rank ninetieth percentile of the measured observations. At {{bench.folio.large}} documents, the largest observed call counts for completing a search with hits were {{bench.folio.large.hit_cold_pages}} with FOLIO caches cleared and {{bench.folio.large.hit_warm_pages}} with them reused.

![The horizontal axis gives documents per synthetic workspace. Points mark median wall time and caps mark the empirical ninetieth percentile. Live search and citation replay share a logarithmic time scale and compare cleared and reused FOLIO process caches. Other operations use separate linear scales. Whole-corpus search includes document continuation calls.](figures/folio-scaling.png)

In fresh workspaces, median and upper-tail ingestion times were {{bench.folio.ingest.txt}} ms for plain text, {{bench.folio.ingest.md}} ms for Markdown, {{bench.folio.ingest.docx}} ms for DOCX, and {{bench.folio.ingest.pdf}} ms for PDF. The complete worked workflow took {{bench.folio.worked}} ms. It ingests the trial note, anchors the passages, records and revises the assessment, attaches the simulated decisions, and verifies the finished workspace. Separate ingest and worked-workflow timings include record publication. [Worked inquiry](#a-trial-note-acquires-a-qualifying-passage) · [Raw workspace samples](benchmark-data/folio-samples.json)

### Exact replay in fresh workspaces

The P3IF replay benchmark imports each supplied pair into a new workspace, computes the transition, and checks every requested citation side against the bundled reference. For a present side it compares the source digest, pointer, half-open codepoint and byte ranges, and quotation digest. It also checks exact source exports, expected transition fields, native anchor resolution for changes, and workspace integrity. An explicit null represents a verified absence. Identical bytes in A01 and re-encoding in A09 yield contextual citations without graph events. [Reference cases](../tests/fixtures/p3if-public/case-manifest.json) · [Replay receipt](benchmark-data/p3if-replay.json)

| Fixture and role | Graph events | Present sides | Absent sides |
| --- | ---: | ---: | ---: |
| A01, identical bytes | {{fix.a01.events}} | {{fix.a01.present}} | {{fix.a01.absent}} |
| A04, declared change | {{fix.a04.events}} | {{fix.a04.present}} | {{fix.a04.absent}} |
| A09, encoding only | {{fix.a09.events}} | {{fix.a09.present}} | {{fix.a09.absent}} |
| A13, declared change | {{fix.a13.events}} | {{fix.a13.present}} | {{fix.a13.absent}} |
| Total per replay round | {{bench.replay.events}} | {{bench.replay.present_sides}} | {{bench.replay.absent_sides}} |

Each of the four bundled pairs ran {{bench.replay.samples}} measured repetitions. The {{bench.replay.citation_sides}} requested citation sides per suite yielded {{bench.replay.checks}} checks across {{bench.replay.workspaces}} fresh measured workspaces. All checks matched the fixture, including the verified absences. Median phase times are in milliseconds. Retention runs only when the pair has a graph change. The receipt includes each sample and its empirical upper tail.

| Case | Import pair | Transition page | Replay citations | Retain changed declarations | Verify workspace |
| --- | ---: | ---: | ---: | ---: | ---: |
| A01 | {{bench.replay.a01.import_pair}} | {{bench.replay.a01.transition_page}} | {{bench.replay.a01.replay_citations}} | n/a | {{bench.replay.a01.verify_workspace}} |
| A04 | {{bench.replay.a04.import_pair}} | {{bench.replay.a04.transition_page}} | {{bench.replay.a04.replay_citations}} | {{bench.replay.a04.retain_changes}} | {{bench.replay.a04.verify_workspace}} |
| A09 | {{bench.replay.a09.import_pair}} | {{bench.replay.a09.transition_page}} | {{bench.replay.a09.replay_citations}} | n/a | {{bench.replay.a09.verify_workspace}} |
| A13 | {{bench.replay.a13.import_pair}} | {{bench.replay.a13.transition_page}} | {{bench.replay.a13.replay_citations}} | {{bench.replay.a13.retain_changes}} | {{bench.replay.a13.verify_workspace}} |

### Direct pointers and declaration lookup

A deterministic reader answers the same requests for {{bench.nav.cases}} public synthetic revision pairs in ScienceResearch and MathEducation. Both paths use the same in-memory positional index and exact receipt construction. The direct-pointer path uses locations supplied by FOLIO's P3IF evidence output when available. Otherwise it searches the relevant list for the stable ID. The discovery path always performs that search. A missing declaration requires examining the complete relevant list, and a present declaration produces a pointer-based receipt. Both no-change controls perform the same operations in each path. [Navigation runner](../examples/benchmark_p3if_navigation.py) · [Navigation receipt](benchmark-data/p3if-navigation.json)

![Both reader paths start with a prepared snapshot, a declaration kind, and a stable ID. The left uses a supplied pointer where available and searches by ID otherwise. The right always searches by ID. Both return identical checked receipts, including an explicit null span for verified absence. Timing begins after index preparation.](figures/navigation-study-design.png)

| Path | Exact sides | Reader operations | Declarations examined | Suite wall time, median µs |
| --- | ---: | ---: | ---: | ---: |
| Direct pointers when supplied | {{bench.nav.sides}} of {{bench.nav.sides}} | {{bench.nav.pointer.operations}} | {{bench.nav.pointer.examined}} | {{bench.nav.pointer.wall}} |
| Discover by stable ID | {{bench.nav.sides}} of {{bench.nav.sides}} | {{bench.nav.fallback.operations}} | {{bench.nav.fallback.examined}} | {{bench.nav.fallback.wall}} |

Per pass through the suite, both paths correctly returned {{bench.nav.present}} present sides and {{bench.nav.absent}} verified absences. They made the same {{bench.nav.lookups}} pointer lookups, and supplied pointers eliminated {{bench.nav.saved}} stable-ID searches. The median within-round reduction in suite wall time was {{bench.nav.paired_wall}} µs. The {{bench.nav.samples}} measured rounds yielded {{bench.nav.case_rounds}} paired case observations. The runner rotates case order across rounds and alternates which path runs first. Each timed batch runs {{bench.nav.passes}} complete passes through its case per path. Times exclude import, index building, and grading. [Raw navigation observations](benchmark-data/p3if-navigation-samples.json)

![Rows are synthetic P3IF cases. The left panel counts declarations examined per case pass. The right plots the median within-pair wall-time difference, calculated as pointer route minus stable-ID route in microseconds per pass. Negative values favor the pointer route. Asterisks mark no-change controls. Both paths verified all {{bench.nav.sides}} citation sides per suite.](figures/navigation-ablation.png)

### Navigation in larger declaration arrays

A separate controlled run increases the number of declarations about tenfold while keeping the same fixture pairs and citation requests. The runner inserts generated declarations with unique IDs, shared across the Before and After snapshots. The requested IDs, original quotation bytes, and the comparison events carry across sizes. Exact proof checks account for the new locations and source digests. Both paths returned all {{bench.scale.sides}} requested citation sides at each size. [Scale runner](../examples/benchmark_p3if_navigation_scale.py) · [Scale receipt](benchmark-data/p3if-navigation-scale.json)

| Arrays | Indexed declarations | Examined with pointers | Examined by discovery | Median with pointers (µs) | Median by discovery (µs) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | {{bench.scale.1.declarations}} | {{bench.scale.1.pointer.examined}} | {{bench.scale.1.fallback.examined}} | {{bench.scale.1.pointer.wall}} | {{bench.scale.1.fallback.wall}} |
| Expanded | {{bench.scale.10.declarations}} | {{bench.scale.10.pointer.examined}} | {{bench.scale.10.fallback.examined}} | {{bench.scale.10.pointer.wall}} | {{bench.scale.10.fallback.wall}} |

Counts describe a full suite pass after indexing. Wall medians use {{bench.scale.repeats}} measured paired rounds at each size. The added declarations increase the work of stable-ID searches while preserving the available exact pointer hints. The measured wall times include lookup and proof assembly after preparation. [Raw scale samples](benchmark-data/p3if-navigation-scale-samples.json)

![Grouped bars compare supplied pointers and stable-ID lookup on original and expanded synthetic arrays. The horizontal labels give the indexed declaration count. The left panel counts declarations examined per suite pass. The right shows median suite wall time in microseconds after index preparation. Both paths verified all {{bench.scale.sides}} citation sides at each size.](figures/p3if-navigation-scale.png)

### Scope of the measurements

These runs characterize serialized operations on the stated synthetic workloads in the reported local environment. Search measurements include the formats and replay dependencies in the test corpus. The P3IF reader measures a narrower in-memory stage, so its latency should be read alongside the separate import and verification measurements. Repetition characterizes observed latency and replay consistency for the same cases. Additional corpus shapes, storage hardware, concurrency, and human review outcomes require their own measurements. [Evaluation methods](evaluation.md#current-benchmark-methods) · [Reproduce the evidence](reproducibility.md)

## 7. Interpretive limits and future evaluation

The workspace timings characterize execution on the stated synthetic workloads. Exact receipts establish what the tested replay and reader paths return. The validity of an assessment depends on the available sources, the inquiry scope, and the reasoning recorded for that assessment.

### What inference requires beyond replay

FOLIO works over locally retained sources and records. A verified citation answers what the named representation contained at the requested occurrence. The inquiry and its rubric specify the scope of assessment. The review preserves the named decision on that version. The underlying source can still contain errors, and unselected evidence or alternatives can change the interpretation.

An evaluation should distinguish failures of fixity, scope, judgment, and process. Fixity concerns the source bytes, parser, and quote. Scope concerns selection of documents and alternatives. Judgment concerns attribution, relevance, and the inference. Process concerns how review was conducted. Replay can detect a source or citation mismatch. Assessing the other failures requires evidence and procedures beyond the byte check.

A denominator swap illustrates how exact quotations can coexist with a flawed inference. Liu, Zhang, and Liang report that, on average, {{verifiability.sentences}} of generated sentences are fully supported by citations and {{verifiability.citations}} of citations support their associated sentence. A draft that swaps the denominators could claim that {{verifiability.citations}} of generated sentences were fully supported. Both values would still match the source, while the second assertion would misstate the result. Correcting it requires retaining the spans and checking which quantity belongs to each denominator. This is a proposed reading exercise. [Liu, Zhang, and Liang, 2023](https://aclanthology.org/2023.findings-emnlp.467/)

### Source coverage and local custody

The store publishes records individually at content-addressed names. A failed batch can leave the portion whose dependencies were already retained. Cooperating writers share publication checks, and filesystem access can permit later changes. A workspace generation digest names the record IDs an operation observed. Verification separately checks retained bytes and dependencies. A multi-object transaction or signed chain of custody would require additional mechanisms.

UTF-8 text retains its submitted sequence. DOCX and PDF extraction records unavailable regions. The PDF policy pins pypdf {{pdf.pin}} and locates text within the extracted page. In a synthetic test, the PDF content stream emits a footnote before the visually earlier sentence that it qualifies. Both passages replay in extraction order. The locator therefore needs separate visual verification when position on the page matters. OCR remains outside the extraction policy. Local records, HTML exports, and bundles can disclose selected text and attribution. Encryption and authenticated identities require separate controls. [Source limits](sources.md) · [Privacy and trust](privacy.md)

Availability and custody can change on a different machine or at a later time. The published artifact can state the source and parser it requires and the names of inputs it observed. A subsequent replay must check access and the same identities again. Preservation across institutions additionally requires access arrangements, retention commitments, and review of what an exported excerpt can disclose. PREMIS gives that word an operational meaning: recorded fixity checks and migrations as events, the agents responsible for them, and rights statements that travel with the material. FOLIO records none of these as preservation events. [PREMIS Data Dictionary, version 3.0](https://www.loc.gov/standards/premis/v3/)

Availability shapes the denominator of any replay comparison. A workflow that refuses hard-to-replay material could appear more accurate if those refusals were discarded. Report unavailable material, refused requests, and verified absence separately. Word and PDF extraction expose a particular text representation. Context24 illustrates a broader coverage question by linking scientific claims to the figures, tables, and methods passages that ground them. A comparison should count material outside the extraction policy as a coverage outcome. [Evaluation design](evaluation.md) · [Data statements](https://aclanthology.org/Q18-1041/) · [Chan et al., 2024, Context24](https://aclanthology.org/2024.sdp-1.3/)

### Human studies of navigation and revision

A participant evaluation would separate finding the correct source occurrence from producing a better-supported revision. A source-location comparison could use the same viewer with and without supplied locations and score exact occurrence within a time limit. A revision comparison could use FOLIO and a versioned document workflow with equivalent materials and opportunity to explain a decision. Independent reviewers could assess whether the revised wording attributes the new evidence to the correct passage and limits the claim accordingly. [Evaluation design](evaluation.md) · [Li, Higgins, and Deeks, 2019](https://doi.org/10.1002/9781119536604.ch5)

Repeated judgments share participants or document families. Recruitment and document sampling should therefore be planned together, and analyses should retain refusals and timeouts. Instruction, units of annotation, categories, and missingness rules belong in the study protocol. A comparison with repeated conditions should also account for order and carry-over. [Westfall, Kenny, and Judd, 2014](https://doi.org/10.1037/xge0000014) · [Artstein and Poesio, 2008](https://doi.org/10.1162/coli.07-034-r2) · [Klie, Eckart de Castilho, and Gurevych, 2024](https://doi.org/10.1162/coli_a_00516) · [Dwan et al., 2019](https://doi.org/10.1136/bmj.l4378)

## 8. What a later reviewer can recover

A retained inquiry connects a quotation, the scope in which it was used, and the decision on a particular assessment. The synthetic trial note demonstrates this chain across an added witness, and A04 traces it across a graph change. Bundled replay cases check present quotations and verified absences. The workspace benchmark characterizes execution at different sizes, and the paired reader benchmark compares the work of two paths to the same requested citations. These checks give later readers concrete records to inspect and repeat. Effects on how people assess evidence and revise their interpretations remain questions for participant studies.

## References and artifacts

### Publications

- Artstein, Ron, and Massimo Poesio. 2008. “Inter-Coder Agreement for Computational Linguistics.” *Computational Linguistics* 34 (4), 555–596. [doi:10.1162/coli.07-034-r2](https://doi.org/10.1162/coli.07-034-r2)
- Baethge, Christopher, and Hannah Jergas. 2025. “Systematic Review and Meta-Analysis of Quotation Inaccuracy in Medicine.” *Research Integrity and Peer Review* 10, 13. [doi:10.1186/s41073-025-00173-z](https://doi.org/10.1186/s41073-025-00173-z)
- Barker, Michelle, Neil P. Chue Hong, Daniel S. Katz, Anna-Lena Lamprecht, Carlos Martinez-Ortiz, Fotis Psomopoulos, Jennifer Harrow, Leyla Jael Castro, Morane Gruenpeter, Paula Andrea Martinez, and Tom Honeyman. 2022. “Introducing the FAIR Principles for Research Software.” *Scientific Data* 9, 622. [doi:10.1038/s41597-022-01710-x](https://doi.org/10.1038/s41597-022-01710-x)
- Bender, Emily M., and Batya Friedman. 2018. “Data Statements for Natural Language Processing: Toward Mitigating System Bias and Enabling Better Science.” *Transactions of the Association for Computational Linguistics* 6, 587–604. [doi:10.1162/tacl_a_00041](https://doi.org/10.1162/tacl_a_00041)
- Bird, Steven, and Mark Liberman. 2001. “A Formal Framework for Linguistic Annotation.” *Speech Communication* 33 (1–2), 23–60. [doi:10.1016/S0167-6393(00)00068-6](https://doi.org/10.1016/S0167-6393(00)00068-6)
- Blake, William. *Milton*, plate 40, lines 32–36 (E142). In *The Complete Poetry and Prose of William Blake*, edited by David V. Erdman, electronic edition. [Blake Digital Text Project](https://blake.lib.asu.edu/html/milton.html)
- Blischak, John D., Peter Carbonetto, and Matthew Stephens. 2019. “Creating and Sharing Reproducible Research Code the workflowr Way.” *F1000Research* 8, 1749. [doi:10.12688/f1000research.20843.1](https://doi.org/10.12688/f1000research.20843.1)
- Braun, Virginia, and Victoria Clarke. 2021. “One Size Fits All? What Counts as Quality Practice in (Reflexive) Thematic Analysis?” *Qualitative Research in Psychology* 18 (3), 328–352. [doi:10.1080/14780887.2020.1769238](https://doi.org/10.1080/14780887.2020.1769238)
- Brinckman, Adam, Kyle Chard, Niall Gaffney, Mihael Hategan, Matthew B. Jones, Kacper Kowalik, Sivakumar Kulasekaran, Bertram Ludäscher, Bryce D. Mecum, Jarek Nabrzyski, Victoria Stodden, Ian J. Taylor, Matthew J. Turk, and Kandace Turner. 2019. “Computing Environments for Reproducibility: Capturing the ‘Whole Tale.’” *Future Generation Computer Systems* 94, 854–867. [doi:10.1016/j.future.2017.12.029](https://doi.org/10.1016/j.future.2017.12.029)
- Buckingham Shum, Simon, Enrico Motta, and John Domingue. 2000. “ScholOnto: An Ontology-Based Digital Library Server for Research Documents and Discourse.” *International Journal on Digital Libraries* 3 (3), 237–248. [doi:10.1007/s007990000034](https://doi.org/10.1007/s007990000034)
- Buneman, Peter, Sanjeev Khanna, and Wang-Chiew Tan. 2001. “Why and Where: A Characterization of Data Provenance.” In *Database Theory — ICDT 2001*, Lecture Notes in Computer Science 1973, 316–330. [doi:10.1007/3-540-44503-X_20](https://doi.org/10.1007/3-540-44503-X_20)
- Chan, Chu Sern Joel, Aakanksha Naik, Matthew Akamatsu, Hanna Bekele, Erin Bransom, Ian Campbell, and Jenna Sparks. 2024. “Overview of the Context24 Shared Task on Contextualizing Scientific Claims.” *Proceedings of the Fourth Workshop on Scholarly Document Processing*, 12–21. [ACL Anthology](https://aclanthology.org/2024.sdp-1.3/)
- Chan, Joel, Matthew Akamatsu, David Vargas, Lukas Kawerau, and Michael Gartner. 2024. “Steps Towards an Infrastructure for Scholarly Synthesis.” arXiv preprint 2407.20666. [doi:10.48550/arXiv.2407.20666](https://doi.org/10.48550/arXiv.2407.20666)
- Chang, Hasok. 2012. “Pluralism in Science: A Call to Action.” In *Is Water H₂O?*, 253–301. Springer. [doi:10.1007/978-94-007-3932-1_5](https://doi.org/10.1007/978-94-007-3932-1_5)
- Chawathe, Sudarshan S., Anand Rajaraman, Hector Garcia-Molina, and Jennifer Widom. 1996. “Change Detection in Hierarchically Structured Information.” *Proceedings of ACM SIGMOD*, 493–504. [doi:10.1145/233269.233366](https://doi.org/10.1145/233269.233366)
- Ciccarese, Paolo, Stian Soiland-Reyes, Khalid Belhajjame, Alasdair J. G. Gray, Carole Goble, and Tim Clark. 2013. “PAV Ontology: Provenance, Authoring and Versioning.” *Journal of Biomedical Semantics* 4, 37. [doi:10.1186/2041-1480-4-37](https://doi.org/10.1186/2041-1480-4-37)
- Clark, Tim, Paolo N. Ciccarese, and Carole A. Goble. 2014. “Micropublications: A Semantic Model for Claims, Evidence, Arguments and Annotations in Biomedical Communications.” *Journal of Biomedical Semantics* 5, 28. [doi:10.1186/2041-1480-5-28](https://doi.org/10.1186/2041-1480-5-28)
- Conklin, Jeff, and Michael L. Begeman. 1988. “gIBIS: A Hypertext Tool for Exploratory Policy Discussion.” *Proceedings of the 1988 ACM Conference on Computer-Supported Cooperative Work*, 140–152. [doi:10.1145/62266.62278](https://doi.org/10.1145/62266.62278)
- Data Citation Synthesis Group. 2014. *Joint Declaration of Data Citation Principles*. Edited by Maryann Martone. FORCE11. [doi:10.25490/a97f-egyk](https://doi.org/10.25490/a97f-egyk)
- Di Cosmo, Roberto, Morane Gruenpeter, and Stefano Zacchiroli. 2020. “Referencing Source Code Artifacts: A Separate Concern in Software Citation.” *Computing in Science & Engineering* 22 (2), 33–43. [doi:10.1109/MCSE.2019.2963148](https://doi.org/10.1109/MCSE.2019.2963148)
- Dwan, Kerry, Tianjing Li, Douglas G. Altman, and Diana Elbourne. 2019. “CONSORT 2010 Statement: Extension to Randomised Crossover Trials.” *BMJ* 366, l4378. [doi:10.1136/bmj.l4378](https://doi.org/10.1136/bmj.l4378)
- Gneiting, Tilmann, and Adrian E. Raftery. 2007. “Strictly Proper Scoring Rules, Prediction, and Estimation.” *Journal of the American Statistical Association* 102 (477), 359–378. [doi:10.1198/016214506000001437](https://doi.org/10.1198/016214506000001437)
- Greenberg, Steven A. 2009. “How Citation Distortions Create Unfounded Authority: Analysis of a Citation Network.” *BMJ* 339, b2680. [doi:10.1136/bmj.b2680](https://doi.org/10.1136/bmj.b2680)
- Groth, Paul, Andrew Gibson, and Jan Velterop. 2010. “The Anatomy of a Nanopublication.” *Information Services & Use* 30 (1–2), 51–56. [doi:10.3233/ISU-2010-0613](https://doi.org/10.3233/ISU-2010-0613)
- Holland, Paul W. 1986. “Statistics and Causal Inference.” *Journal of the American Statistical Association* 81 (396), 945–960. [doi:10.1080/01621459.1986.10478354](https://doi.org/10.1080/01621459.1986.10478354)
- Kalibera, Tomas, and Richard Jones. 2013. “Rigorous Benchmarking in Reasonable Time.” *Proceedings of the 2013 International Symposium on Memory Management*, 63–74. [doi:10.1145/2464157.2464160](https://doi.org/10.1145/2464157.2464160)
- Kleppmann, Martin, Adam Wiggins, Peter van Hardenberg, and Mark McGranaghan. 2019. “Local-First Software: You Own Your Data, in Spite of the Cloud.” *Proceedings of Onward! 2019*, 154–178. [doi:10.1145/3359591.3359737](https://doi.org/10.1145/3359591.3359737)
- Klie, Jan-Christoph, Michael Bugert, Beto Boullosa, Richard Eckart de Castilho, and Iryna Gurevych. 2018. “The INCEpTION Platform: Machine-Assisted and Knowledge-Oriented Interactive Annotation.” *Proceedings of the 27th International Conference on Computational Linguistics: System Demonstrations*, 5–9. [ACL Anthology](https://aclanthology.org/C18-2002/)
- Klie, Jan-Christoph, Richard Eckart de Castilho, and Iryna Gurevych. 2024. “Analyzing Dataset Annotation Quality Management in the Wild.” *Computational Linguistics* 50 (3), 817–866. [doi:10.1162/coli_a_00516](https://doi.org/10.1162/coli_a_00516)
- Kuhn, Tobias, and Michel Dumontier. 2014. “Trusty URIs: Verifiable, Immutable, and Permanent Digital Artifacts for Linked Data.” In *The Semantic Web: Trends and Challenges*, 395–410. [doi:10.1007/978-3-319-07443-6_27](https://doi.org/10.1007/978-3-319-07443-6_27)
- Levins, Richard. 1966. “The Strategy of Model Building in Population Biology.” *American Scientist* 54 (4), 421–431. [Primary article](https://www.zoology.ubc.ca/let/pdfs/Levins1966.pdf)
- Li, Tianjing, Julian P. T. Higgins, and Jonathan J. Deeks. 2019. “Collecting Data.” In *Cochrane Handbook for Systematic Reviews of Interventions*, 109–141. Wiley. [doi:10.1002/9781119536604.ch5](https://doi.org/10.1002/9781119536604.ch5)
- Liu, Nelson, Tianyi Zhang, and Percy Liang. 2023. “Evaluating Verifiability in Generative Search Engines.” *Findings of the Association for Computational Linguistics: EMNLP 2023*, 7001–7025. [doi:10.18653/v1/2023.findings-emnlp.467](https://doi.org/10.18653/v1/2023.findings-emnlp.467)
- Longino, Helen E. 2002. *The Fate of Knowledge*. Princeton University Press, paperback, ISBN 9780691088761. [Publisher record](https://press.princeton.edu/books/paperback/9780691088761/the-fate-of-knowledge)
- Marshall, Catherine C. 1997. “Annotation: From Paper Books to the Digital Library.” *Proceedings of the Second ACM International Conference on Digital Libraries*, 131–140. [doi:10.1145/263690.263806](https://doi.org/10.1145/263690.263806)
- Munzner, Tamara. 2009. “A Nested Model for Visualization Design and Validation.” *IEEE Transactions on Visualization and Computer Graphics* 15 (6), 921–928. [doi:10.1109/TVCG.2009.111](https://doi.org/10.1109/TVCG.2009.111)
- National Academies of Sciences, Engineering, and Medicine. 2019. *Reproducibility and Replicability in Science*. The National Academies Press. [doi:10.17226/25303](https://doi.org/10.17226/25303)
- Pavlick, Ellie, and Tom Kwiatkowski. 2019. “Inherent Disagreements in Human Textual Inferences.” *Transactions of the Association for Computational Linguistics* 7, 677–694. [doi:10.1162/tacl_a_00293](https://doi.org/10.1162/tacl_a_00293)
- Phelps, Thomas A., and Robert Wilensky. 2000. “Robust Intra-Document Locations.” *Computer Networks* 33 (1–6), 105–118. [doi:10.1016/S1389-1286(00)00043-8](https://doi.org/10.1016/S1389-1286(00)00043-8)
- Plank, Barbara. 2022. “The ‘Problem’ of Human Label Variation: On Ground Truth in Data, Modeling and Evaluation.” *Proceedings of the 2022 Conference on Empirical Methods in Natural Language Processing*, 10671–10682. [doi:10.18653/v1/2022.emnlp-main.731](https://doi.org/10.18653/v1/2022.emnlp-main.731)
- Rauber, Andreas, Mark Parsons, and RDA Data Citation WG. 2025. *Precise, Actionable Reference to Dynamic Data: Recommendations of the Working Group on Data Citation (WGDC)*. Version 2, 31 July 2025. Research Data Alliance. [doi:10.15497/RDA00132](https://doi.org/10.15497/RDA00132)
- Reiter, Raymond. 1978. “On Closed World Data Bases.” In *Logic and Data Bases*, 55–76. [doi:10.1007/978-1-4684-3384-5_3](https://doi.org/10.1007/978-1-4684-3384-5_3)
- Shneiderman, Ben. 1996. “The Eyes Have It: A Task by Data Type Taxonomy for Information Visualizations.” *Proceedings of the 1996 IEEE Symposium on Visual Languages*, 336–343. [doi:10.1109/VL.1996.545307](https://doi.org/10.1109/VL.1996.545307)
- Shotton, David. 2010. “CiTO, the Citation Typing Ontology.” *Journal of Biomedical Semantics* 1 (Suppl. 1), S6. [doi:10.1186/2041-1480-1-S1-S6](https://doi.org/10.1186/2041-1480-1-S1-S6)
- Silberzahn, Raphael, Eric L. Uhlmann, Daniel P. Martin, et al. 2018. “Many Analysts, One Data Set: Making Transparent How Variations in Analytic Choices Affect Results.” *Advances in Methods and Practices in Psychological Science* 1 (3), 337–356. [doi:10.1177/2515245917747646](https://doi.org/10.1177/2515245917747646)
- Smith, Arfon M., Daniel S. Katz, Kyle E. Niemeyer, and FORCE11 Software Citation Working Group. 2016. “Software Citation Principles.” *PeerJ Computer Science* 2, e86. [doi:10.7717/peerj-cs.86](https://doi.org/10.7717/peerj-cs.86)
- Soiland-Reyes, Stian, et al. 2022. “Packaging Research Artefacts with RO-Crate.” *Data Science* 5 (2), 97–138. [doi:10.3233/DS-210053](https://doi.org/10.3233/DS-210053)
- Stevens, S. S. 1946. “On the Theory of Scales of Measurement.” *Science* 103 (2684), 677–680. [doi:10.1126/science.103.2684.677](https://doi.org/10.1126/science.103.2684.677)
- Teufel, Simone, Advaith Siddharthan, and Dan Tidhar. 2006. “Automatic Classification of Citation Function.” *Proceedings of the 2006 Conference on Empirical Methods in Natural Language Processing*, 103–110. [ACL Anthology W06-1613](https://aclanthology.org/W06-1613/)
- Wadden, David, Shanchuan Lin, Kyle Lo, Lucy Lu Wang, Madeleine van Zuylen, Arman Cohan, and Hannaneh Hajishirzi. 2020. “Fact or Fiction: Verifying Scientific Claims.” *Proceedings of the 2020 Conference on Empirical Methods in Natural Language Processing*, 7534–7550. [doi:10.18653/v1/2020.emnlp-main.609](https://doi.org/10.18653/v1/2020.emnlp-main.609)
- Westfall, Jacob, David A. Kenny, and Charles M. Judd. 2014. “Statistical Power and Optimal Design in Experiments in Which Samples of Participants Respond to Samples of Stimuli.” *Journal of Experimental Psychology: General* 143 (5), 2020–2045. [doi:10.1037/xge0000014](https://doi.org/10.1037/xge0000014)
- Wilkinson, Mark D., et al. 2016. “The FAIR Guiding Principles for Scientific Data Management and Stewardship.” *Scientific Data* 3, 160018. [doi:10.1038/sdata.2016.18](https://doi.org/10.1038/sdata.2016.18)
- Wilkinson, Thomas M., RJ Cordes, Scott David, and Daniel Ari Friedman. 2023. “The Properties, Processes, and Perspectives Inter-Framework (P3IF): Multiplexing Interdisciplinary Requirements Frameworks to Manage Information Risk and Foster Cognitive Security.” Preprint. Zenodo. [doi:10.5281/zenodo.10034511](https://doi.org/10.5281/zenodo.10034511)
- Zobel, Justin, and Alistair Moffat. 2006. “Inverted Files for Text Search Engines.” *ACM Computing Surveys* 38 (2), article 6. [doi:10.1145/1132956.1132959](https://doi.org/10.1145/1132956.1132959)

### Standards and specifications

- Association for Computing Machinery. 2020. *Artifact Review and Badging*. Version 1.1, 24 August 2020. [ACM policy](https://www.acm.org/publications/policies/artifact-review-and-badging-current)
- Barker, Michelle, et al. 2022. *FAIR Principles for Research Software (FAIR4RS Principles)*. Version 1.0, 24 May 2022. Research Data Alliance Working Group Recommendation. [doi:10.15497/RDA00068](https://doi.org/10.15497/RDA00068)
- Bryan, P., K. Zyp, and M. Nottingham. 2013. *JavaScript Object Notation (JSON) Pointer*. RFC 6901, Proposed Standard. [doi:10.17487/RFC6901](https://doi.org/10.17487/RFC6901)
- Farrell, S., D. Kutscher, C. Dannewitz, B. Ohlman, A. Keranen, and P. Hallam-Baker. 2013. *Naming Things with Hashes*. RFC 6920, Proposed Standard. [doi:10.17487/RFC6920](https://doi.org/10.17487/RFC6920)
- Kunze, J., J. Littman, E. Madden, J. Scancella, and C. Adams. 2018. *The BagIt File Packaging Format (V1.0)*. RFC 8493, Informational. [doi:10.17487/RFC8493](https://doi.org/10.17487/RFC8493)
- Library of Congress. 2015. *PREMIS Data Dictionary for Preservation Metadata*, version 3.0. [PREMIS site](https://www.loc.gov/standards/premis/v3/)
- Moreau, Luc, and Paolo Missier, eds. 2013. *PROV-DM: The PROV Data Model*. W3C Recommendation, 30 April 2013. [Dated recommendation](https://www.w3.org/TR/2013/REC-prov-dm-20130430/)
- Rundgren, A., B. Jordan, and S. Erdtman. 2020. *JSON Canonicalization Scheme (JCS)*. RFC 8785, Informational. [doi:10.17487/RFC8785](https://doi.org/10.17487/RFC8785)
- Sanderson, Robert, Paolo Ciccarese, and Benjamin Young, eds. 2017. *Web Annotation Data Model*. W3C Recommendation, 23 February 2017, sections 4.2.4–4.2.5. [Dated recommendation](https://www.w3.org/TR/2017/REC-annotation-model-20170223/)
- Van de Sompel, H., M. Nelson, and R. Sanderson. 2013. *HTTP Framework for Time-Based Access to Resource States — Memento*. RFC 7089, Informational. [doi:10.17487/RFC7089](https://doi.org/10.17487/RFC7089)
- W3C. 2023. *Web Content Accessibility Guidelines (WCAG) 2.2*. W3C Recommendation, 5 October 2023. Success criteria 2.1.1 Keyboard (Level A) and 2.3.3 Animation from Interactions (Level AAA). [Dated recommendation](https://www.w3.org/TR/2023/REC-WCAG22-20231005/)
- Whistler, Ken, ed. 2026. *Unicode Normalization Forms*. Unicode Standard Annex #15, revision 58, Unicode 18.0.0, 12 August 2026. [Dated annex](https://www.unicode.org/reports/tr15/tr15-58.html)

### Software and study artifacts

- Friedman, Daniel Ari. 2026. *FOLIO: Frame-Oriented Library of Inquiry Objects*. Software, development version {{software.version}} based on version 0.3.0. The printed edition links to the exact revision in the publicly viewable source repository. [Repository](https://github.com/docxology/FOLIO)
- Friedman, Daniel Ari. 2026a. *P3IF interchange and comparison software*. Vendored interface revision `e3bf81e`. [Pinned interchange v1](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/docs/interchange.md) · [Pinned measurement methods](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/docs/manuscript/METHODS.md) · [Software citation file](https://github.com/docxology/p3if/blob/e3bf81edd60439a227d04a84f2505c31ca6138e7/CITATION.cff)
- Gius, Evelyn, Jan Christoph Meister, Malte Meister, Immanuel von Detten, Marco Petris, and Stefanie Messner. 2026. *CATMA*. Software, concept DOI, which resolved to version 7.4.0 on 24 November 2026. [doi:10.5281/zenodo.1470118](https://doi.org/10.5281/zenodo.1470118)
