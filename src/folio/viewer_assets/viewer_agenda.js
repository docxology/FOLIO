const spanDetail = (documentId, span) => {
  const result = element("div", "", "audit-item");
  const text = documents.get(documentId)?.text;
  result.append(metadata([
    ["Document", documentLabel(documentId)], ["Document ID", documentId],
    ["Unicode codepoint span", `[${span.start}, ${span.end})`],
    ["Structural locators", locatorsFor({document_id: documentId, ...span}).join("\n")],
  ]));
  const excerpt = typeof text === "string" ? codepointSlice(text, span) : null;
  if (excerpt === null) result.append(notice("Exact source excerpt unavailable."));
  else result.append(element("blockquote", excerpt));
  return result;
};
const inspectAgenda = (item, opener) => {
  const content = element("div");
  content.append(element("p", item.detail), metadata([
    ["Category", readable(item.category)], ["Document ID", item.document_id],
    ["Frame ID", item.frame_id], ["Position", item.position_key],
  ]));
  item.record_ids.forEach((id) => content.append(identity("Related record", id), recordButton(id)));
  if (item.spans.length) content.append(paginated(item.spans, (span) => spanDetail(item.document_id, span), "No source intervals.", "Agenda source intervals"));
  showInspection(item.title, content, opener);
};
const renderAgenda = () => {
  node("agenda-results").append(paginated(supplement.agenda.items, (item) => {
    const row = element("article", "", "audit-item");
    row.append(element("h3", item.title), element("p", item.detail), element("p", readable(item.category), "muted"));
    const refs = [...new Set([item.document_id, item.frame_id, ...item.record_ids].filter(Boolean))];
    if (refs.length) {
      const shown = refs.slice(0, 3).map(shortId).join(" · ");
      row.append(identity("References", refs.length > 3 ? `${shown} · ${refs.length - 3} more` : shown));
    }
    const button = element("button", "Inspect");
    button.type = "button";
    button.addEventListener("click", () => inspectAgenda(item, button));
    row.append(button);
    return row;
  }, "No administrative work of these categories was projected from this snapshot.", "Agenda"));
};
const inspectGap = (gap, opener) => {
  const content = element("div");
  content.append(metadata([
    ["Source", gap.source_available ? "Available" : "Unavailable"],
    ["Document ID", gap.document_id], ["Frame ID", gap.frame_id],
    ["Position", gap.position_key], ["Offset unit", "Unicode codepoints, half-open [start, end)"],
  ]), list(gap.reasons, "No gap diagnostics recorded."));
  const spans = [
    ...gap.outside_selected_anchors.map((span) => ({...span, category: "Outside selected passages"})),
    ...gap.selected_unassessed.map((span) => ({...span, category: "Selected but unassessed"})),
  ];
  content.append(paginated(spans, (span) => {
    const result = element("section");
    result.append(element("h3", span.category), spanDetail(gap.document_id, span));
    return result;
  }, "No uncovered source intervals recorded for this document-position pair.", "Gap intervals"));
  showInspection("Exact source gaps", content, opener);
};
const renderGaps = () => {
  node("source-gaps").append(paginated(inspection.source_gaps, (gap) => {
    const content = element("article", "", "audit-item");
    content.append(element("h3", `${documentLabel(gap.document_id)} · ${frameLabel(gap.frame_id)} · ${gap.position_key}`), metadata([
      ["Source", gap.source_available ? "Available" : "Unavailable"],
      ["Intervals outside selected passages", gap.outside_selected_anchors.length],
      ["Selected but unassessed intervals", gap.selected_unassessed.length],
    ]));
    const button = element("button", "Inspect exact excerpts");
    button.type = "button";
    button.addEventListener("click", () => inspectGap(gap, button));
    content.append(button);
    return content;
  }, "No source gap records for the selected universe.", "Source gap"));
};
