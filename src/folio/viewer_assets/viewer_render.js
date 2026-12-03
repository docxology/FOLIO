const renderFirstResult = (cell) => {
  const first = node("inspect-first");
  node("first-result").hidden = !cell;
  first.onclick = cell ? () => inspectCell(cell, first) : null;
  if (!cell) return;
  const citation = anchors.get(cell.anchor_id);
  const position = positionFor(cell)?.label || cell.position_key;
  const state = stateLabels.get(cell.status) || readable(cell.status);
  const quote = citation?.anchor?.exact || "Passage unavailable";
  const retained = citation?.anchor && !citation.available ? "Unverified quotation: " : "";
  node("first-result-context").textContent = `${documentLabel(cell.document_id)} · ${position} · ${state}`;
  node("first-result-quote").textContent = retained + quote;
};
const renderComparison = () => {
  const selected = filters();
  const activeFilters = Object.values(selected).filter(Boolean).length;
  node("filter-summary").textContent = activeFilters ? `· ${activeFilters} active` : "";
  const matches = inspection.cells.filter((cell) =>
    (!selected.document || cell.document_id === selected.document) &&
    (!selected.frame || cell.frame_id === selected.frame) &&
    (!selected.state || cell.status === selected.state) &&
    (!selected.freshness || (selected.freshness === "none" ? !cell.assessments.length : cell.assessments.some((item) => item.freshness === selected.freshness)))
  );
  const pages = Math.max(1, Math.ceil(matches.length / pageSize));
  page = Math.min(page, pages - 1);
  const visible = matches.slice(page * pageSize, (page + 1) * pageSize);
  renderFirstResult(visible[0]);
  node("result-count").textContent = `${matches.length} of ${inspection.cells.length} passage-position cells`;
  node("page-number").textContent = `Page ${page + 1} of ${pages}`;
  node("previous-page").disabled = page === 0;
  node("next-page").disabled = page + 1 >= pages;
  const container = node("comparison-results");
  container.setAttribute("aria-label", `Passage results, page ${page + 1} of ${pages}`);
  container.replaceChildren();
  if (!matches.length) {
    const empty = element("div", "", "empty");
    empty.append(element("h3", inspection.cells.length ? "No cells match these filters" : "No selected passage-position cells"), element("p", inspection.cells.length ? "Reset the filters or choose another document, frame, state or freshness." : "This inquiry contains no selected passages for comparison. Retained source text and coverage gaps remain available below."));
    container.append(empty);
    return;
  }
  const table = element("table");
  table.setAttribute("role", "table");
  table.append(element("caption", `Showing ${page * pageSize + 1}–${page * pageSize + visible.length}. Inspect a cell for exact source, definitions and history.`));
  const head = element("thead");
  const headings = element("tr");
  [
    ["Passage", "passage-column"], ["Frame / position", "frame-column"],
    ["State", "state-column"], ["Freshness", "freshness-column"], ["Inspect", "action-column"],
  ].forEach(([title, className]) => {
    const heading = element("th", title, className);
    heading.scope = "col";
    headings.append(heading);
  });
  head.append(headings);
  const body = element("tbody");
  visible.forEach((cell) => {
    const citation = anchors.get(cell.anchor_id);
    const anchor = citation?.anchor;
    const row = element("tr");
    row.setAttribute("role", "row");
    const passage = element("th");
    passage.scope = "row";
    passage.setAttribute("role", "rowheader");
    passage.append(element("span", "Passage", "cell-label"));
    if (anchor && !citation.available) passage.append(element("p", "Unverified retained quotation", "row-meta"));
    passage.append(element("p", anchor?.exact || "Passage unavailable", "quote-preview"), element("p", `${documentLabel(cell.document_id)} · ${anchor ? `[${anchor.start}, ${anchor.end})` : "Offsets unavailable"}`, "row-meta"), element("p", `Anchor ${cell.anchor_id}`, "row-meta"));
    const frame = element("td");
    frame.append(element("span", "Frame / position", "cell-label"), element("span", positionFor(cell)?.label || cell.position_key, "position-label"), element("span", `${frameLabel(cell.frame_id)} · ${cell.position_key}`, "freshness"), element("p", `Frame ${cell.frame_id}`, "row-meta"));
    const state = element("td");
    state.append(element("span", "State", "cell-label"), stateTag(cell.status));
    state.append(element("p", `Citation: ${readable(cell.citation_eligibility || "unchecked")}`, "freshness"));
    if (cell.document_id && !documents.get(cell.document_id)?.available) state.append(element("p", "Document source unavailable", "freshness"));
    const scope = (cell.scopes || []).find((item) => item.assessment_id === cell.current_assessment_id);
    if (scope?.projection === "projected") state.append(element("p", `Authored in inquiry ${shortId(scope.origin_inquiry_id)}; shown here by target and frame`, "freshness"));
    if (scope?.projection === "origin_unknown") state.append(element("p", "Authoring inquiry not recorded", "freshness"));
    if (cell.passage_status && cell.passage_status !== cell.status) state.append(element("p", `Per passage: ${readable(cell.passage_status)}`, "freshness"));
    if (cell.witness_for?.length) state.append(element("p", `Cited as witness for ${cell.witness_for.map(shortId).join(", ")}`, "freshness"));
    if (scope?.evidence_outside_selection?.length) state.append(element("p", `Witness outside this selection: ${scope.evidence_outside_selection.map(shortId).join(", ")}`, "freshness"));
    const freshness = element("td");
    freshness.append(element("span", "Freshness", "cell-label"), element("span", freshnessLabel(cell), "freshness"));
    const action = element("td");
    const button = element("button", "Inspect", "primary");
    button.type = "button";
    button.setAttribute("aria-label", `Inspect ${positionFor(cell)?.label || cell.position_key}, ${documentLabel(cell.document_id)}, anchor ${shortId(cell.anchor_id)}`);
    button.addEventListener("click", () => inspectCell(cell, button));
    action.append(button);
    [frame, state, freshness, action].forEach((item) => item.setAttribute("role", "cell"));
    row.append(passage, frame, state, freshness, action);
    body.append(row);
  });
  table.append(head, body);
  container.append(table);
};
const policyDetail = (policy) => {
    const result = element("div", "", "audit-item");
    const original = records.get(policy.policy_id);
    result.append(element("h3", policy.name), metadata([
      ["Comparison", policy.available ? "Available" : "Unavailable"],
      ["Interpretation", "Editorial intention"], ["Authority", original?.authority],
      ["Metric", original?.metric], ["Denominator rule", original?.denominator],
      ["Rationale", original?.rationale], ["Policy ID", policy.policy_id],
      ["Comparison scope", "Selected inquiry passages, with policy document filters and exclusions."],
    ]));
    policy.targets.forEach((target) => result.append(element("h4", target.position_key), metadata([
      ["Editorial target", target.target], ["Actual", target.actual], ["Deviation", target.deviation],
      ["Denominator", target.denominator],
    ])));
    const methodology = element("div");
    methodology.append(metadata([
      ["Declared exclusions", policy.exclusions], ["Applied exclusions", policy.applied_exclusions],
      ["Excluded anchor IDs", policy.excluded_anchors], ["Unavailable reasons", policy.reasons],
    ]));
    if (original) methodology.append(rawRecord(policy.policy_id, original));
    result.append(disclosure("Exclusions, availability and policy record", methodology));
    return result;
};
const renderPolicies = () => {
  const container = node("policies");
  if (!inspection.report.policies.length) container.append(element("p", "No editorial policy is attached to this inquiry's frames.", "muted"));
  inspection.report.policies.forEach((policy) => container.append(policyDetail(policy)));
};
const renderSources = () => {
  inspection.documents.forEach((item) => {
    const content = element("div", "", "audit-item");
    content.append(element("h3", documentLabel(item.document_id)), identity("Document ID", item.document_id), metadata([
      ["Availability", item.available ? "Available" : "Unavailable"], ["Text length, Unicode codepoints", item.text_length],
      ["Citation eligibility", readable(item.citation_eligibility || "unchecked")],
      ["Parser", item.document?.parser.name], ["Parser version", item.document?.parser.version],
      ["Normalization", item.document?.parser.normalization], ["Text SHA-256", item.document?.text_sha256],
      ["Source SHA-256", item.document?.source_sha256],
    ]));
    if (!item.available) content.append(notice("This source could not be verified. Use an intact workspace and compatible parser, then export a new snapshot."));
    if (item.reasons.length) content.append(disclosure("Source verification details", list(item.reasons)));
    if (item.text !== null && item.text !== undefined) content.append(disclosure("Read exact extracted text", element("pre", item.text, "source-text")));
    else if (item.available) content.append(notice("Exact extracted text is unavailable in this snapshot."));
    if (item.structure) {
      const structure = element("div");
      structure.append(list(item.structure.limitations, "No extraction limitations recorded"));
      item.structure.regions.forEach((region) => structure.append(metadata([
        ["Locator", region.locator], ["Availability", region.available ? "Available" : "Unavailable"],
        ["Unicode span", region.available ? `[${region.start}, ${region.end})` : null], ["Reason", region.reason],
      ])));
      content.append(disclosure("Structural locators and extraction limitations", structure));
    }
    node("sources").append(content);
  });
};
const startViewer = () => {
  const inquiry = inspection.inquiry;
  document.title = `FOLIO · ${inquiry.name}`;
  node("inquiry-name").textContent = inquiry.name;
  node("inquiry-question").textContent = inquiry.question;
  node("inquiry-definition").textContent = inquiry.definition;
  node("universe").textContent = `${inspection.documents.length} selected documents · ${inspection.anchors.length} selected passages · ${inspection.frames.length} frames`;
  node("inquiry-metadata").append(metadata([
    ["Inquiry ID", inspection.inquiry_id], ["Key / version", `${inquiry.key} / ${inquiry.version}`],
    ["Rationale", inquiry.rationale], ["Scope", scopeDetail(inquiry.scope)], ["Previous inquiry", inquiry.revision_of],
  ]));
  node("export-identity").textContent = `Inquiry ${inspection.inquiry_id}`;
  inspection.documents.forEach((item) => {
    const option = element("option", `${documentLabel(item.document_id)} · ${shortId(item.document_id)}${item.available ? "" : " · unavailable"}`);
    option.value = item.document_id;
    filterNode("document").append(option);
  });
  inspection.frames.forEach((item) => {
    const option = element("option", `${frameLabel(item.frame_id)} · ${shortId(item.frame_id)}`);
    option.value = item.frame_id;
    filterNode("frame").append(option);
  });
  stateLabels.forEach((label, state) => {
    const option = element("option", label);
    option.value = state;
    filterNode("state").append(option);
  });
  const definitions = [
    ["Observed", "The assessment records a position as expressed; inspect stance and engagement separately."],
    ["Not observed", "Assessed within this frame without observing this position."],
    ["Not assessed", "An assessment explicitly records that this position was not assessed."],
    ["No assessment", "No assessment record exists for this passage-position pair."],
    ["Abstained", "The assessor declined a position judgment."],
    ["Not applicable", "The assessment records the frame or position as inapplicable."],
    ["Conflicting", "A retained assessment explicitly records conflict."],
    ["Historical only", "Retained judgments exist, but none supplies a current assessment."],
    ["Ambiguous", "Several unresolved current interpretations prevent a unique result."],
    ["Undetermined", "Applicability or an authoritative state cannot be determined."],
    ["Unavailable", "Source, frame, anchor or supporting material cannot be verified."],
    ["Citation mismatch", "Retained source bytes or citation metadata disagree with their immutable record."],
  ];
  definitions.forEach(([label, definition]) => node("legend").append(element("dt", label), element("dd", definition)));
  node("issues").append(list([...inspection.issues, ...inspection.report.issues], "No inspection issues recorded."));
  node("inspection-limits").append(metadata([
    ["Inspection limits", inspection.limits], ["Included provenance records", inspection.records.length],
    ["Current assessments", inspection.report.current_assessments],
    ["Historical assessments", inspection.report.historical_assessments],
    ["Ambiguous assessments", inspection.report.ambiguous_assessments],
  ]));
  const compact = window.matchMedia("(max-width: 700px)");
  const configureFilters = () => { node("filter-panel").open = !compact.matches; };
  compact.addEventListener("change", configureFilters);
  configureFilters();
  fields.forEach((field) => filterNode(field).addEventListener("change", () => { page = 0; renderComparison(); }));
  node("filters").addEventListener("submit", (event) => event.preventDefault());
  node("filters").addEventListener("reset", () => {
    fields.forEach((field) => { filterNode(field).value = ""; });
    page = 0;
    renderComparison();
  });
  const turnPage = (offset) => { page += offset; renderComparison(); focusResults(node("comparison-results")); };
  node("previous-page").addEventListener("click", () => turnPage(-1));
  node("next-page").addEventListener("click", () => turnPage(1));
  renderComparison();
  renderAgenda();
  renderGaps();
  renderLedger();
  renderPolicies();
  renderSources();
};
startViewer();
