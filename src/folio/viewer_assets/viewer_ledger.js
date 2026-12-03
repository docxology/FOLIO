const decisionsFor = (kind, field, id) => [...records.entries()].filter(([, item]) => item.kind === kind && item[field] === id);
const actionStatuses = new Map(supplement.action_statuses.map(({id, status}) => [id, status]));
const hasVerifiedClosure = (id) => recordObservations.get(id)?.state === "verified";
const decisionStatus = (reviews) => {
  const decisions = new Set(reviews.map(([, review]) => review.decision));
  if (!decisions.size) return "unreviewed";
  return decisions.size > 1 ? "conflicting" : [...decisions][0];
};
const optionLabel = (option) => `${frameLabel(option.frame_id)} · ${option.position_key} · frame ${option.frame_id}`;
const retainedHistory = (title, entries, empty) => {
  const content = element("section", "", "detail-section");
  content.append(element("h3", title), paginated(entries, ([id, record]) => {
    const result = element("article", "", "audit-item");
    result.append(identity("Record ID", id));
    if ((record.kind === "inquiry_action_review" || record.kind === "inquiry_action_outcome") && !hasVerifiedClosure(id)) {
      result.append(eligibilityDetail(id));
    }
    result.append(ledgerRecordDetail(id, record), recordButton(id, "Inspect provenance"));
    return result;
  }, empty, title));
  return content;
};
const actionDetail = (id, action) => {
  const result = element("div");
  const reviews = decisionsFor("inquiry_action_review", "action_id", id);
  result.append(metadata([
    ["Action key / version", `${action.key} / ${action.version}`], ["Current retained review status", actionStatuses.get(id) ?? "Unavailable"],
    ["Author", action.author], ["Authored", action.authored_at], ["Rationale", action.rationale],
    ["Inquiry ID", action.inquiry_id], ["Previous action", action.revision_of],
    ["Proposed observation", action.proposed_observation],
    ["Falsification conditions", action.falsification_conditions],
    ["Assumptions", action.assumptions], ["Limitations", action.limitations],
    ["Execution", "This is a recorded proposal. FOLIO does not execute it."],
  ]), element("h3", "Alternatives"));
  action.alternatives.forEach((alternative) => result.append(metadata([
    ["Qualified position", optionLabel(alternative.position)],
    ["Predicted outcome", alternative.predicted_outcome], ["Implication", alternative.implication],
  ])));
  const contexts = element("div");
  action.context_ids.forEach((contextId) => contexts.append(identity("Context ID", contextId), recordButton(contextId)));
  result.append(disclosure("Explicit context records", contexts));
  result.append(retainedHistory("Independent action reviews", reviews, "Unreviewed: no decision records exist."));
  result.append(retainedHistory("Recorded outcomes", decisionsFor("inquiry_action_outcome", "action_id", id), "No outcomes recorded."));
  return result;
};
const reviewDetail = (review) => {
  const entries = [
    ["Decision", review.decision], ["Reviewer", review.reviewer],
    ["Reviewed", review.reviewed_at], ["Rationale", review.rationale],
  ];
  switch (review.kind) {
    case "reanchor_review":
      entries.push(["Selected candidate", review.selected_candidate], ["New anchor", review.new_anchor_id]);
      break;
    case "inquiry_action_review":
    case "frame_operation_review":
      break;
    default:
      throw new TypeError(`Unsupported review kind: ${review.kind}`);
  }
  return metadata(entries);
};
const outcomeDetail = (id, outcome) => {
  const result = element("div");
  const snapshotLabel = hasVerifiedClosure(id)
    ? "Consulted-review status at recording"
    : "Retained consulted-review status at recording (historical only)";
  result.append(metadata([
    ["Outcome key / version", `${outcome.key} / ${outcome.version}`], ["Summary", outcome.summary],
    ["Author", outcome.author], ["Recorded", outcome.recorded_at],
    [snapshotLabel, outcome.review_status_at_recording],
    ["Consulted review IDs", outcome.review_ids], ["Previous outcome", outcome.revision_of],
    ["Limitations", outcome.limitations],
    ["Interpretation", "Recorded observation; this historical snapshot does not imply action approval."],
  ]));
  outcome.observations.forEach((observation) => result.append(metadata([
    ["Qualified position", optionLabel(observation.position)],
    ["Observed", observation.observation], ["Implication", observation.implication],
  ])));
  outcome.evidence_ids.forEach((id) => result.append(identity("Evidence ID", id), recordButton(id, "Inspect evidence")));
  return result;
};
const operationDetail = (id, operation) => {
  const result = element("div");
  const reviews = decisionsFor("frame_operation_review", "operation_id", id);
  result.append(metadata([
    ["Operation", readable(operation.action)], ["Retained review status", decisionStatus(reviews)],
    ["Proposer", operation.proposer], ["Authored", operation.authored_at],
    ["Rationale", operation.rationale], ["Assumptions", operation.assumptions],
    ["Input frame IDs", operation.input_frame_ids], ["Output frame IDs", operation.output_frame_ids],
    ["Run ID", operation.run_id], ["Relation promotion", "Review does not promote a proposal into a frame relation."],
  ]));
  operation.position_mappings.forEach((mapping) => result.append(metadata([
    ["Source position", optionLabel(mapping.source)], ["Target position", optionLabel(mapping.target)],
  ])));
  if (operation.relation) {
    const relation = operation.relation;
    result.append(element("h3", "Proposed relation"), metadata([
      ["Kind", readable(relation.kind)], ["Endpoints", relation.endpoints.map(optionLabel)],
      ["Scope", relation.scope], ["Universe", relation.universe], ["Logic", relation.logic],
      ["Conditions", relation.conditions], ["Rationale", relation.rationale],
    ]));
  }
  result.append(retainedHistory("Independent operation reviews", reviews, "No operation reviews recorded."));
  return result;
};
const reanchorDetail = (id, proposal) => {
  const result = element("div");
  const reviews = decisionsFor("reanchor_review", "proposal_id", id);
  result.append(element("blockquote", proposal.exact), metadata([
    ["Original anchor", proposal.original_anchor_id], ["Target document", proposal.target_document_id],
    ["Target structure fingerprint", proposal.target_structure_id], ["Algorithm", proposal.algorithm_version],
    ["Candidates truncated", proposal.truncated], ["Candidate limit", proposal.candidate_limit],
    ["Retained review status", decisionStatus(reviews)],
    ["Interpretation", "Candidates remain proposals until an explicit reviewed candidate is recorded."],
  ]));
  result.append(paginated(proposal.candidates.map((candidate, index) => ({candidate, index})), ({candidate, index}) => {
    const content = element("div", "", "audit-item");
    content.append(element("h3", `Candidate ${index}`), element("blockquote", candidate.exact), metadata([
      ["Unicode codepoint span", `[${candidate.start}, ${candidate.end})`], ["Locators", candidate.locators],
      ["Exact prefix", candidate.prefix], ["Exact suffix", candidate.suffix],
    ]));
    return content;
  }, "No exact candidates recorded.", "Reanchor candidates"));
  result.append(retainedHistory("Independent reanchor reviews", reviews, "No reanchor reviews recorded."));
  return result;
};
const ledgerRecordDetail = (id, record) => {
  switch (record.kind) {
    case "inquiry_action": return actionDetail(id, record);
    case "inquiry_action_outcome": return outcomeDetail(id, record);
    case "frame_operation": return operationDetail(id, record);
    case "reanchor_proposal": return reanchorDetail(id, record);
    case "inquiry_action_review":
    case "frame_operation_review":
    case "reanchor_review": return reviewDetail(record);
    case "evidence": return evidenceDetail(record);
    default: return recordMetadata(record);
  }
};
const renderLedger = () => {
  const entries = [...records.entries()].filter(([, record]) => ["inquiry_action", "frame_operation", "reanchor_proposal"].includes(record.kind));
  node("action-ledger").append(paginated(entries, ([id, record]) => {
    const row = element("article", "", "audit-item");
    row.append(element("h3", record.key || `${readable(record.kind)}${record.action ? ` · ${readable(record.action)}` : ""}`), identity("Record ID", id), eligibilityDetail(id));
    if (record.kind === "inquiry_action") row.append(metadata([
      ["Review status", actionStatuses.get(id) ?? "Unavailable"],
      ["Proposed observation", record.proposed_observation],
      ["Recorded outcomes", decisionsFor("inquiry_action_outcome", "action_id", id).length],
    ]));
    row.append(recordButton(id, "Inspect history"));
    return row;
  }, "No action, frame operation or reanchor proposal belongs to this snapshot.", "Accountable history"));
};
