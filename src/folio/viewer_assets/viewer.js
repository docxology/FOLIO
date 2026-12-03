"use strict";

// The Python boundary serializes a closed, validated InquiryInspection. Source and
// record strings only enter text nodes; they never become markup or navigation.
const element = (tag, text = "", className = "") => {
  const result = document.createElement(tag);
  result.textContent = text;
  if (className) result.className = className;
  return result;
};
const node = (id) => {
  const result = document.getElementById(id);
  if (!result) throw new ReferenceError(`Missing viewer element: ${id}`);
  return result;
};
const inspection = JSON.parse(node("folio-data").textContent);
const supplement = JSON.parse(node("folio-supplement").textContent);
const documents = new Map(inspection.documents.map((item) => [item.document_id, item]));
const anchors = new Map(inspection.anchors.map((item) => [item.anchor_id, item]));
const frames = new Map(inspection.frames.map((item) => [item.frame_id, item]));
const records = new Map(inspection.records.map((item) => [item.id, item.record]));
const recordObservations = new Map(inspection.records.map((item) => [item.id, item.eligibility]));
const recordLinks = new Map(supplement.links.map((item) => [item.id, item.links]));
const ledgerFreshness = new Map(supplement.freshness.map((item) => [item.id, item]));
const readable = (value) => value.replaceAll("_", " ");
const shortId = (value) => value ? `${value.slice(0, 12)}…` : "Unavailable ID";
const present = (value) => value === null || value === undefined || value === "" ? "Unavailable / not recorded" : typeof value === "string" ? value : JSON.stringify(value, null, 2);
const identity = (label, value) => element("p", `${label}: ${present(value)}`, "identity");
const notice = (message) => {
  const result = element("p", "", "notice");
  result.append(element("span", message, "reading"));
  return result;
};
const list = (values, empty = "None recorded") => {
  if (!values.length) return element("p", empty, "muted");
  const result = element("ul");
  values.forEach((value) => {
    const item = element("li");
    item.append(displayValue(value));
    result.append(item);
  });
  return result;
};
const fieldLabel = (key) => readable(key.charAt(0).toUpperCase() + key.slice(1));
const recordMetadata = (record) => metadata(Object.entries(record)
  .filter(([key]) => key !== "schema_version")
  .map(([key, value]) => [fieldLabel(key), value]));
const displayValue = (value) => {
  if (value instanceof HTMLElement) return value;
  if (Array.isArray(value)) return list(value);
  if (value !== null && typeof value === "object") return recordMetadata(value);
  return document.createTextNode(present(value));
};
const metadata = (entries) => {
  const result = element("dl", "", "metadata");
  entries.forEach(([label, value]) => {
    const detail = element("dd");
    detail.append(displayValue(value));
    result.append(element("dt", label), detail);
  });
  return result;
};
const scopeDetail = (scope) => metadata([
  ["Domain", scope.domain], ["Population", scope.population], ["Time", scope.time],
  ["Scale", scope.scale], ["Purpose", scope.purpose], ["Boundaries", scope.boundaries],
]);
const codepointSlice = (text, {start, end}) => {
  if (start < 0 || end <= start) return null;
  let from = 0;
  let offset = 0;
  for (let point = 0; point < end; point += 1) {
    if (offset >= text.length) return null;
    if (point === start) from = offset;
    offset += text.codePointAt(offset) > 0xffff ? 2 : 1;
  }
  return text.slice(from, offset);
};
const focusResults = (result) => {
  result.focus({preventScroll: true});
  result.scrollIntoView({block: "start", behavior: "instant"});
};
const disclosure = (title, content) => {
  const result = element("details");
  result.append(element("summary", title), content);
  return result;
};
const rawRecord = (id, record) => disclosure(`${readable(record.kind)} record · ${shortId(id)}`, element("pre", JSON.stringify({id, record}, null, 2)));
const stateLabels = new Map([
  ["observed", "Observed"], ["not_observed", "Not observed"],
  ["not_applicable", "Not applicable"], ["not_assessed", "Not assessed"],
  ["abstained", "Abstained"], ["conflicting", "Conflicting"],
  ["no_assessment", "No assessment"], ["historical_only", "Historical only"],
  ["ambiguous", "Ambiguous"], ["undetermined", "Undetermined"],
  ["unavailable", "Unavailable"], ["mismatch", "Citation mismatch"],
]);
const stateTag = (state) => {
  const result = element("span", stateLabels.get(state) || readable(state), "state");
  result.dataset.state = state;
  return result;
};
const freshnessLabel = (cell) => {
  const values = [...new Set(cell.assessments.map((item) => item.freshness))];
  return values.length ? values.map((value) => value === "stale" ? "Historical / stale" : readable(value)).join(" · ") : "No assessment";
};
const documentLabel = (id) => {
  const index = inspection.documents.findIndex((item) => item.document_id === id);
  return index < 0 ? "Unavailable document" : `Document ${index + 1}`;
};
const frameLabel = (id) => frames.get(id)?.frame?.key || `Unavailable frame ${shortId(id)}`;
const positionFor = (cell) => frames.get(cell.frame_id)?.frame?.positions.find((item) => item.key === cell.position_key);
const locatorsFor = (anchor) => {
  const structure = documents.get(anchor.document_id)?.structure;
  if (!structure) return ["Structural locator unavailable"];
  const regions = structure.regions.filter((region) => region.available && region.start < anchor.end && region.end > anchor.start);
  return regions.length ? regions.map((region) => region.locator) : ["No overlapping structural locator"];
};
const fields = ["document", "frame", "state", "freshness"];
const filterNode = (field) => node(`filter-${field}`);
const filters = () => Object.fromEntries(fields.map((field) => [field, filterNode(field).value]));
let page = 0;
const pageSize = 30;
let returnFocus = null;
const systemTheme = window.matchMedia("(prefers-color-scheme: dark)");
const setTheme = () => {
  const preference = node("theme").value;
  const dark = preference === "system" ? systemTheme.matches : preference === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
};
node("theme").addEventListener("change", setTheme);
systemTheme.addEventListener("change", setTheme);
setTheme();
node("close-dialog").addEventListener("click", () => node("cell-dialog").close());
node("cell-dialog").addEventListener("close", () => {
  if (returnFocus?.isConnected) returnFocus.focus();
  returnFocus = null;
});
