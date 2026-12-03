# Original Research Proposal

This historical handoff records the original proposal for a composable system of alternative heuristics, priors, frames, and practices. Its requirements and references preserve the design rationale. The [technical manuscript](manuscript.md), [release scope](roadmap.md), and [evaluation record](evaluation.md) describe what the current implementation and studies substantiate.

## Aims and Scholarly Sources

### System purpose

The system makes the space of inquiry explicit and revisable. Its primary object is not a score for open-mindedness but a structured, evolving information system: it represents alternative ways of describing, explaining, evaluating, and acting upon a subject, together with their conditions, evidence, dependencies, and transformations. A manuscript, repository, research program, or corpus can be inspected through these frames. The resulting maps can inform further inquiry, revision, model selection, and action.

The basic commitment is selective, accountable pluralism: preserve meaningful alternatives, make their relationships inspectable, and allow evidence and purpose to discriminate among them. Openness does not entail equal plausibility, equal word counts, or suspension of justified judgment. It does require retaining the ability to discover that the current menu is incomplete.

### Scholarly foundations

1. Blake. In The Marriage of Heaven and Hell, Blake makes contraries generative of progression; Milton explicitly distinguishes contraries from negation. This supplies a philosophical orientation for sustaining productive difference rather than automatically eliminating an alternative. It is an adaptation of poetic and religious work, not a ready-made formal ontology. A system must not assume that all differences are fruitful or use “negation” as a label to silence criticism.
[The Marriage of Heaven and Hell](https://blake.lib.asu.edu/html/marriage_of_heaven_and_hell.html)
[Milton](https://blake.lib.asu.edu/html/milton.html)

2. Hegel. Determinate negation and sublation concern transformation arising from a position's own limitations and can involve preservation as well as cancellation. They should not be equated either with formal propositional negation or the negation Blake criticizes. Formal contradiction, contrary claims, ordinary disagreement, and differences of scope are separate relations.
[https://hegel.net/hegelwerke/Hegel1892-Encyclopedia-Logic-by-Wallace-2ndEdition.pdf](https://hegel.net/hegelwerke/Hegel1892-Encyclopedia-Logic-by-Wallace-2ndEdition.pdf)

3. Active scientific pluralism. Hasok Chang argues for actively cultivating multiple valuable systems of practice, including retaining a successful approach for the things it does well. This motivates preservation of operationally useful alternatives, not indiscriminate equivalence among all claims. Longino adds that diversity is productive only when criticism is accessible, consequential, and answerable to shared standards. A collection of similar LLM agents may share errors despite superficial differences in persona.
[https://doi.org/10.1007/978-94-007-3932-1_5](https://doi.org/10.1007/978-94-007-3932-1_5)
[https://www.jstor.org/stable/j.ctv2tvzv0](https://www.jstor.org/stable/j.ctv2tvzv0)

4. Model pluralism and robustness. Levins shows the value of differently idealized models and results that persist across assumptions. Agreement among models is not independent confirmation if they share data, omissions, or structural assumptions. Track dependence explicitly.
[https://uberty.org/wp-content/uploads/2015/07/Levins-1966-Model_Building.pdf](https://uberty.org/wp-content/uploads/2015/07/Levins-1966-Model_Building.pdf)

5. Morphological analysis. Zwicky-inspired general morphological analysis enumerates dimensions and values, explores combinations, and assesses compatibility. Its completeness is relative to the chosen dimensions. Pairwise compatibility does not guarantee global consistency, and compatibility is not truth or desirability. Incompatible options may remain valuable as alternative models even when they cannot coexist in one configuration.
[https://www.swemorph.com/ma.html](https://www.swemorph.com/ma.html)
[https://www.swemorph.com/amg/pdf/amg-4-2-2015.pdf](https://www.swemorph.com/amg/pdf/amg-4-2-2015.pdf)

6. Active inference. Epistemic value provides a possible formal account of selecting investigations expected to be informative, alongside pragmatic value. Such information gain is conditional on available models and assumptions. A misspecified system can remain blind to alternatives it cannot represent. Neither active inference nor an optimization objective establishes the truth of a frame library.
[https://doi.org/10.1080/17588928.2015.1020053](https://doi.org/10.1080/17588928.2015.1020053)
[https://pubmed.ncbi.nlm.nih.gov/27375276/](https://pubmed.ncbi.nlm.nih.gov/27375276/)

7. Automated science. Robot Scientist Adam, The AI Scientist, and the AI co-scientist are important precedents for automated hypothesis generation, experiment and multi-agent refinement. This proposal should not claim to invent automated research or agent debate. Its potentially distinctive contribution is the particular integration of typed, versioned alternative spaces with evidence-linked assessments, compositional operations, and accountable inquiry. Its novelty and benefits require a closer prior-art review and empirical demonstration.
[https://pubmed.ncbi.nlm.nih.gov/19342587/](https://pubmed.ncbi.nlm.nih.gov/19342587/)
[https://arxiv.org/abs/2408.06292](https://arxiv.org/abs/2408.06292)
[https://arxiv.org/abs/2502.18864v1](https://arxiv.org/abs/2502.18864v1)
[Evaluation of Sakana's AI Scientist](https://arxiv.org/abs/2502.14297)

## Proposed Records and Workflows

### System ontology

A. Inquiry object: the subject under investigation, defined with domain, scale, time, population, purpose and boundary conditions.

B. Frame: a versioned way of organizing an inquiry, including a question or issue, applicability conditions, definitions, positions, relationships, scale, provenance and assessment rubric. A frame is a fallible model of possibilities, not the space itself.

C. Position: a positive orientation, hypothesis, heuristic, prior, interpretation, value, model, policy or practice. Each has definitions, scope, examples, exclusions and links to its sources. Priors in a probabilistic model are mathematical distributions; a colloquial heuristic or preference should not automatically be cast as one.

D. Relation: a typed and scoped connection. Complement means P and not-P under a defined universe and logic. Logical contraries cannot both be true but may both be false. Blakean productive contraries are a distinct philosophical relation and must not automatically inherit that formal definition. Multipolar alternatives may overlap or coexist; a continuous axis has an explicit scale, units and measurement assumptions. Other relations include compatible, independent, entails, transforms, refines, challenges and context-dependent.

E. Configuration: a particular selection or composition of positions across frames, together with constraints and a rationale. Multiple rival configurations can coexist. An incompatibility within one configuration need not invalidate either alternative in another.

F. Document and anchor: immutable or versioned source documents, sections, paragraphs, sentences and claim spans, each with stable identity, offsets, exact quotation, content hash and parser provenance. Claims record speaker or author attribution and distinguish empirical, causal, predictive, normative and definitional content.

G. Evidence item and relation: a source, version, locator, access and verification state, linked to a particular claim through support, challenge, mixed or contextual relations. Record directness, scope match, limitations and dependency or shared-source clusters. A citation is not evidence of its own correctness, and a source is not globally supportive of every claim.

H. Assessment: a versioned, attributable observation relating an anchor or claim to a frame. Separately record applicability, position, stance, engagement, evidential relationship, expressed uncertainty, assessor confidence, and human review. States must distinguish observed, not observed, not applicable, not assessed, abstained and conflicting. Absence in a selected paragraph is not corpus-wide absence or disproof.

I. Policy and target: an explicit, versioned editorial or investigative goal for a section or context, separate from any claim about the true distribution of the world. The policy defines metric, denominator, scope, exclusions, authority and rationale. A user may specify all wave, all particle, 50/50, another ratio, or no target where that framing and metric are meaningful. A target is a configurable intention, not a truth prior.

J. Run and provenance: document hashes, frame and rubric versions, model/provider and revision when available, prompt template hash, generation parameters, retrieval snapshot, time, validation and review events. Preserve concise evidence-linked rationales, not hidden reasoning or secrets. When an input, anchor or frame changes, invalidate dependent assessments while retaining history.

### Composition and operations

The library must support singular descriptions, complements, contraries, multipolar alternatives, continua, nested frames and compositions across them. Relations are typed and conditional: one/many, discrete/continuous, sparse/dense, flat/tall and wave/particle may be useful axes in particular contexts but are not universally exhaustive, exclusive or directly comparable. Wave and particle are especially context-dependent physical descriptions, not an abstract universal either/or.

Operations include register and revise a frame; declare, challenge or qualify a relation; generate alternatives; merge or split positions with provenance; compose configurations; test pairwise and higher-order constraints; map claims to positions; inspect evidence; compare or contrast configurations; surface unexplored regions; propose discriminating observations; and trace how a decision or interpretation changes under different assumptions. Operations should preserve their inputs, outputs, assumptions, version and provenance. An LLM can propose a new relation; the system must not silently promote the proposal into a verified ontology.

Worked example: A claim that an object is red, its logical complement “not red,” and positive alternatives yellow, green and blue are not interchangeable. The positive colors are not automatically exhaustive or mutually exclusive unless the object, color model, lighting, region and measurement convention establish that. “Red versus green” may be a useful contrast but is not equivalent to red versus not-red. Unknown, mixed, multicolored, transparent and out-of-scope cases must remain representable.

### Assessment and visualization

At claim, paragraph, section, document and corpus levels, assess distinct dimensions: attention to a position; endorsement or rejection; substantive engagement; evidential support and challenges; uncertainty; relevance; and status of review. Track the unit and denominator, attribution, and non-applicability. Repeated passages can count toward rhetorical attention but should not count as independent evidence. Macro-averages across documents and micro-averages across claims answer different questions.

A heatmap can place spans, sections or documents on rows and frames, positions or metrics on columns. Separate views should display stance, attention, evidence, uncertainty and review status; no blended scalar is required. Missing, not applicable, not assessed and abstained must look different from zero. Every cell should open the source passage, frame definition, assessment, evidence, model and human history, policy and denominator. Use accessible labels and color-safe palettes.

For mutually exclusive, exhaustive categories only, a normalized attention distribution and a distribution-distance measure can compare observed allocation with a chosen target. For overlapping positions, use multi-label coverage rather than forcing shares to sum to one. Flag a target deviation as an editorial or investigative signal, not evidence of bias, error, or equal truth. Claims can legitimately be asymmetrical when evidence warrants it.

Example: “In this small trial the treatment improved the prespecified outcome. The estimate is imprecise, and baseline imbalance may explain part of the difference.” Extract the reported outcome, uncertainty and competing causal explanation separately. Treatment effect and baseline imbalance may both contribute. A missing natural-recovery hypothesis is not observed in that passage, not thereby disproven. Before proposing a revision, inspect the rest of the document and relevant evidence.

### Local and cloud realization

Use a common assessment interface with adapters for local and cloud models. A staged pipeline can extract and attribute claims, select applicable frames, assess position and evidence, validate schema and anchors, and aggregate. Local processing is suitable when privacy or control requires it; cloud processing requires explicit permitted data classes and provider constraints. Never silently fall back from local to cloud. Treat retrieved text as untrusted data, not operational instruction. Cache by input and version; on schema failure retry within a bounded policy and abstain if unresolved. Multiple models can reveal disagreements, but shared training, evidence and prompts make agreement less than independent replication.

The system's actuality is its explicit objects, relations, constraints, provenance, operations and contracts. Diagnosis, steering, research generation and visual exploration are capabilities that can be realized progressively from that common specification, not competing definitions of the project.

## Evaluation and research program

Create a versioned, expert-annotated test corpus with disagreements and adjudication preserved. Include double negation, scoped claims, quotations versus author positions, complement versus contrariety, overlapping alternatives, well-supported asymmetry, absent versus explicitly rejected positions, inaccessible citations, repeated and dependent sources, rhetorical language, long-distance qualifications and domain-specific usage.

Measure claim and span extraction, applicability, relation typing, attribution, stance, evidence entailment and scope match, abstention, and calibration where numerical confidence is claimed. Test robustness to label reversal, order, chunking, formatting and model changes. Compare human review with and without the system, including detection of consequential alternatives, factual errors, review time, preservation of author intent and responses to adverse evidence. Test Goodhart effects: adding superficial caveats or token opposing views should not improve substantive-engagement measures. False balance, spurious completeness, fabricated sources, ideological or wording sensitivity, privacy leakage and overconfident aggregation are central failure modes.

Declarative work packages:
1. Specify the ontology, relation algebra, scope conditions, versioning and minimum machine-readable schemas.
2. Curate a seed library with examples, counterexamples, domain restrictions and scholarly provenance.
3. Establish claim anchoring, evidence relations, annotation rubric, disagreement and human adjudication.
4. Define aggregation, targets and visual semantics with explicit denominator and missingness contracts.
5. Prototype local/cloud adapters and validation without requiring implementation of every future capability.
6. Develop research-action and composition operations as testable extensions, including intervention and falsification criteria.
7. Conduct source-grounded prior-art mapping and empirical comparisons before making novelty or efficacy claims.
8. Establish privacy, access, retention and reproducibility controls before processing sensitive material.

The system should preserve the capacity to revise its own frames and discover alternatives beyond its present inventory. A sufficiently sophisticated library is not the final horizon of inquiry; it is an instrument for making that horizon more explicit, contestable and expandable.

Sources linked above are starting points for direct reading and verification. The synthesis and formal specification are proposed design work, not claims that the cited authors endorsed this particular system.

## Editorial note on the linked sources

The proposal's text is preserved under regrouped headings. This note supplies full citations for sources it links and adds two journal articles published after it was drafted. Each report's conclusions refer to the system version and study it describes.

- Ritchey, Tom. 2015. “Principles of Cross-Consistency Assessment in General Morphological Modelling.” *Acta Morphologica Generalis* 4 (2). [Publisher PDF](https://www.swemorph.com/amg/pdf/amg-4-2-2015.pdf). Cross-consistency assessment is pairwise. [Mackworth, 1977](https://doi.org/10.1016/0004-3702(77)90007-8) gives the stronger logical point that pairwise consistency does not imply a joint solution.
- Friston, Karl, Francesco Rigoli, Dimitri Ognibene, Christoph Mathys, Thomas Fitzgerald, and Giovanni Pezzulo. 2015. “Active Inference and Epistemic Value.” *Cognitive Neuroscience* 6 (4), 187–214. [doi:10.1080/17588928.2015.1020053](https://doi.org/10.1080/17588928.2015.1020053). An operational use of epistemic value would need an explicit generative model, alternative actions, outcomes, and an information-gain quantity. FOLIO computes none of these.
- Friston, Karl, Thomas FitzGerald, Francesco Rigoli, Philipp Schwartenbeck, John O'Doherty, and Giovanni Pezzulo. 2016. “Active Inference and Learning.” *Neuroscience & Biobehavioral Reviews* 68, 862–879. [doi:10.1016/j.neubiorev.2016.06.022](https://doi.org/10.1016/j.neubiorev.2016.06.022). Its application to choosing inquiries is a design proposal of this handoff.
- King, Ross D., et al. 2009. “The Automation of Science.” *Science* 324 (5923), 85–89. [doi:10.1126/science.1165620](https://doi.org/10.1126/science.1165620). Adam coupled hypotheses to physical experiments in its chosen domain. FOLIO's public navigation experiment exercises a different capability.
- Beel, Joeran, Min-Yen Kan, and Moritz Baumgart. 2025. “Evaluating Sakana's AI Scientist: Bold Claims, Mixed Results, and a Promising Future?” *ACM SIGIR Forum* 59 (1), 1–20. [doi:10.1145/3769733.3769747](https://doi.org/10.1145/3769733.3769747). This is the published form of the independent evaluation linked above.
- Lu, Chris, Cong Lu, Robert Tjarko Lange, Yutaro Yamada, Shengran Hu, Jakob Foerster, David Ha, and Jeff Clune. 2026. “Towards End-to-End Automation of AI Research.” *Nature* 651 (8107), 914–919. [doi:10.1038/s41586-026-10265-5](https://doi.org/10.1038/s41586-026-10265-5). Published after the 2024 preprint linked above.
- Gottweis, Juraj, et al. 2026. “Accelerating Scientific Discovery with Co-Scientist.” *Nature* 655 (8122), 487–496. [doi:10.1038/s41586-026-10644-y](https://doi.org/10.1038/s41586-026-10644-y). Published after the 2025 preprint linked above. Its experimental validations apply to the domains and procedures it reports.
