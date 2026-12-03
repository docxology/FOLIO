// Every label and record value is created as a text node. Links are buttons over
// exact embedded identities, never URLs supplied by a source or imported record.
const paginated = (items, renderItem, empty, label) => {
  const result = element("div");
  const content = element("div", "", "paged-results");
  content.tabIndex = -1;
  content.setAttribute("role", "region");
  const navigation = element("nav", "", "pagination");
  navigation.setAttribute("aria-label", `${label} pages`);
  const previous = element("button", "Previous");
  const status = element("span");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  const next = element("button", "Next");
  previous.type = next.type = "button";
  let current = 0;
  const size = 15;
  const render = () => {
    const pages = Math.max(1, Math.ceil(items.length / size));
    content.replaceChildren();
    const visible = items.slice(current * size, (current + 1) * size);
    if (!items.length) content.append(element("p", empty, "muted"));
    visible.forEach((item) => content.append(renderItem(item)));
    status.textContent = `${items.length} items · Page ${current + 1} of ${pages}`;
    content.setAttribute("aria-label", `${label}, page ${current + 1} of ${pages}`);
    previous.disabled = current === 0;
    next.disabled = current + 1 >= pages;
  };
  const turnPage = (offset) => { current += offset; render(); focusResults(content); };
  previous.addEventListener("click", () => turnPage(-1));
  next.addEventListener("click", () => turnPage(1));
  navigation.append(previous, status, next);
  result.append(content, navigation);
  render();
  return result;
};
const showInspection = (title, content, opener) => {
  const dialog = node("cell-dialog");
  if (!dialog.open) returnFocus = opener;
  node("detail-heading").textContent = title;
  node("cell-detail").replaceChildren(content);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  node("close-dialog").focus();
};
const recordButton = (id, label = "Inspect record") => {
  const button = element("button", label);
  button.type = "button";
  button.addEventListener("click", () => inspectRecord(id, button));
  return button;
};
const eligibilityDetail = (id) => {
  const observed = recordObservations.get(id);
  const freshness = ledgerFreshness.get(id);
  const result = element("div");
  result.append(metadata([
    ["Citation eligibility", observed?.state || "Unchecked"],
    ["Revision freshness", freshness?.freshness || "See record inputs"],
  ]));
  if (observed?.reasons.length) result.append(list(observed.reasons));
  if (freshness?.reasons.length) result.append(list(freshness.reasons));
  return result;
};
const provenanceDetail = (id) => {
  const result = element("section", "", "detail-section");
  result.append(element("h3", "Labeled provenance links"));
  const outgoing = (recordLinks.get(id) || []).map((link) => ({...link, owner: id, direction: "Outgoing"}));
  const incoming = [];
  recordLinks.forEach((links, owner) => links.forEach((link) => {
    if (link.target_kind === "record" && link.target_id === id) incoming.push({...link, owner, direction: "Incoming"});
  }));
  result.append(paginated([...outgoing, ...incoming], (link) => {
    const item = element("div", "", "audit-item");
    item.append(metadata([
      ["Direction", link.direction], ["Field", link.field], ["Role", readable(link.role)],
      ["Target kind", readable(link.target_kind)], ["Owner record", link.owner],
      ["Target identity", link.target_id],
    ]));
    const target = link.direction === "Incoming" ? link.owner : link.target_id;
    if (link.target_kind === "record") {
      if (records.has(target)) item.append(recordButton(target, "Follow record"));
      else item.append(notice("Referenced record is unavailable in this snapshot."));
    } else item.append(element("p", "This identity labels a blob or fingerprint; it is not a record or a network link.", "muted"));
    return item;
  }, "No typed links for this record.", "Provenance"));
  return result;
};
const inspectRecord = (id, opener) => {
  const record = records.get(id);
  const content = element("div");
  content.append(identity("Record ID", id), eligibilityDetail(id));
  if (record) {
    content.append(ledgerRecordDetail(id, record), provenanceDetail(id), rawRecord(id, record));
  } else content.append(notice("Record unavailable in this snapshot."));
  showInspection(record ? readable(record.kind) : "Unavailable record", content, opener);
};
