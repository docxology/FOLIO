const evidenceDetail = (evidence) => {
  const result = element("div", "", "audit-item");
  result.append(metadata([
    ["Relation", readable(evidence.relation)], ["Access", readable(evidence.access)],
    ["Verification", readable(evidence.verification)], ["Locator", evidence.locator],
    ["Directness", evidence.directness], ["Scope match", evidence.scope_match],
    ["Dependency clusters", evidence.dependency_clusters.length ? evidence.dependency_clusters.join(", ") : "None recorded"],
    ["Limitations", evidence.limitations.length ? evidence.limitations.join("\n") : "None recorded"],
    ["Claim ID", evidence.claim_id], ["Document ID", evidence.document_id], ["Anchor ID", evidence.anchor_id],
  ]));
  return result;
};
const runDetail = (runId) => {
  const run = records.get(runId);
  if (!run) return notice(`Run unavailable: ${runId}`);
  const result = element("div");
  result.append(metadata([
    ["Assessor", run.assessor], ["Adapter", run.adapter], ["Adapter version", run.adapter_version],
    ["Provider", run.provider], ["Model", run.model], ["Model revision", run.model_revision],
    ["Created", run.created_at], ["Prompt SHA-256", run.prompt_sha256],
    ["Retrieval snapshot", run.retrieval_snapshot], ["Parameters", run.parameters], ["Run ID", runId],
  ]), rawRecord(runId, run));
  return result;
};
const assessmentDetail = (cell) => {
  const result = element("article", "", "assessment");
  const heading = element("div", "", "assessment-heading");
  heading.append(element("h3", `${readable(cell.freshness)} assessment`), stateTag(cell.state));
  const assessment = records.get(cell.assessment_id);
  result.append(heading, identity("Assessment ID", cell.assessment_id));
  result.append(metadata([
    ["Stance", readable(cell.stance)], ["Engagement", readable(cell.engagement)],
    ["Applicability", readable(cell.applicability)], ["Expressed uncertainty", cell.expressed_uncertainty],
    ["Assessor confidence", cell.assessor_confidence],
    ["Citation eligibility", readable(cell.citation_eligibility || "unchecked")],
    ["Rationale", assessment?.rationale], ["Rubric version", assessment?.rubric_version],
    ["Previous assessment", assessment?.revision_of],
  ]));
  if (cell.freshness_reasons.length) result.append(element("h4", "Freshness reasons"), list(cell.freshness_reasons));
  result.append(element("h4", "Attributed review"), metadata([
    ["Status", readable(cell.review.status)], ["Reviewer", cell.review.reviewer],
    ["Reviewed", cell.review.reviewed_at], ["Review note", cell.review.note],
  ]));
  result.append(element("h4", "Evidence and dependence"));
  if (!cell.evidence.length) result.append(element("p", "No evidence record attached. Evidence access and dependence are unavailable.", "muted"));
  cell.evidence.forEach((evidence) => result.append(evidenceDetail(evidence)));
  if (assessment) {
    result.append(element("h4", "Run provenance"), runDetail(assessment.run_id));
    if (assessment.claim_id) {
      const claim = records.get(assessment.claim_id);
      if (claim) result.append(rawRecord(assessment.claim_id, claim));
      else result.append(identity("Unavailable claim", assessment.claim_id));
    }
    result.append(rawRecord(cell.assessment_id, assessment), recordButton(cell.assessment_id, "Inspect labeled provenance"));
  }
  return result;
};
const frameDetail = (cell) => {
  const result = element("section", "", "detail-section");
  const item = frames.get(cell.frame_id);
  const frame = item?.frame;
  result.append(element("h3", "Frame and position"), identity("Frame ID", cell.frame_id));
  if (!frame) {
    result.append(list(item?.reasons || ["Frame record unavailable"]));
    return result;
  }
  result.append(metadata([
    ["Frame", frame.key], ["Version", frame.version], ["Question", frame.question],
    ["Definition", frame.definition], ["Applicability", frame.applicability],
    ["Mode", frame.mode], ["Exhaustive", frame.exhaustive], ["Exclusive", frame.exclusive],
    ["Rubric version", frame.rubric_version], ["Scope", scopeDetail(frame.scope)],
  ]));
  const position = positionFor(cell);
  if (position) result.append(element("h4", position.label), metadata([
    ["Position key", position.key], ["Definition", position.definition], ["Scope", position.scope],
    ["Kind", position.kind], ["Examples", position.examples], ["Exclusions", position.exclusions],
    ["Sources", position.sources],
  ]));
  else result.append(notice(`Position definition unavailable: ${cell.position_key}`));
  result.append(disclosure("Declared relations and their review status", element("pre", JSON.stringify(frame.relations, null, 2))), rawRecord(cell.frame_id, frame), recordButton(cell.frame_id, "Inspect frame provenance"));
  return result;
};
const passageDetail = (cell) => {
  const result = element("section", "", "detail-section");
  const item = anchors.get(cell.anchor_id);
  const anchor = item?.anchor;
  const title = item?.available ? "Exact passage" : anchor ? "Unverified retained quotation" : "Passage unavailable";
  result.append(element("h3", title), identity("Anchor ID", cell.anchor_id));
  if (!anchor) {
    result.append(notice("The anchor could not be verified. Check the saved inquiry before citing this passage."));
    if (item?.reasons.length) result.append(disclosure("Anchor verification details", list(item.reasons)));
    return result;
  }
  const source = documents.get(anchor.document_id);
  result.append(element("blockquote", anchor.exact), metadata([
    ["Document", documentLabel(anchor.document_id)], ["Document ID", anchor.document_id],
    ["Unicode codepoint span", `[${anchor.start}, ${anchor.end})`],
    ["Structural locators", locatorsFor(anchor).join("\n")],
    ["Document source availability", source?.available ? "Available" : "Unavailable"],
    ["Anchor verification", item.available ? "Verified" : "Not verified"],
    ["Citation eligibility", readable(cell.citation_eligibility || "unchecked")],
  ]));
  if (!item.available) {
    result.append(notice("This anchor did not verify. Check the retained source and offsets before citing the quotation."));
    const excerpt = source?.available && typeof source.text === "string" ? codepointSlice(source.text, anchor) : null;
    if (excerpt !== null) result.append(element("h4", "Verified source at recorded offsets"), element("blockquote", excerpt));
  }
  if (item.reasons.length) result.append(disclosure("Anchor verification details", list(item.reasons)));
  if (source?.text !== null && source?.text !== undefined) result.append(disclosure("Exact full source text", element("pre", source.text, "source-text")));
  else result.append(notice("Full source text is unavailable in this snapshot."));
  result.append(rawRecord(cell.anchor_id, anchor), recordButton(cell.anchor_id, "Inspect passage provenance"));
  return result;
};
const inspectCell = (cell, opener) => {
  const title = `${positionFor(cell)?.label || cell.position_key} · ${documentLabel(cell.document_id)}`;
  const detail = element("div");
  const status = element("div", "", "assessment-heading");
  status.append(stateTag(cell.status), element("p", freshnessLabel(cell), "freshness"));
  detail.append(status);
  if (cell.reasons.length) detail.append(disclosure("Inspection diagnostics", list(cell.reasons)));
  const grid = element("div", "", "detail-grid");
  grid.append(passageDetail(cell), frameDetail(cell));
  detail.append(grid, element("h3", "Assessment and review history"));
  if (!cell.assessments.length) detail.append(notice("No assessment exists for this selected passage and position. Stance, engagement, uncertainty, evidence, run and review are unavailable."));
  cell.assessments.forEach((assessment) => detail.append(assessmentDetail(assessment)));
  detail.append(element("h3", "Editorial policy and denominator"));
  const policies = inspection.report.policies.filter((policy) => {
    const original = records.get(policy.policy_id);
    return original?.frame_id === cell.frame_id && (!original.document_ids.length || original.document_ids.includes(cell.document_id));
  });
  if (!policies.length) detail.append(element("p", "No editorial policy applies to this passage and frame. No target or denominator is inferred.", "muted"));
  policies.forEach((policy) => detail.append(policyDetail(policy)));
  showInspection(title, detail, opener);
};
