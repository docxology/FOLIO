(() => {
  "use strict";

  const byId = (id) => document.getElementById(id);
  const number = new Intl.NumberFormat().format;
  const short = (id) => id.slice(0, 12);
  const words = (value) => String(value).replaceAll("_", " ");
  const time = new Intl.DateTimeFormat(undefined, {hour: "numeric", minute: "2-digit", second: "2-digit"});
  const catalogLimit = 12;
  const searchLimit = 12;

  function node(tag, value, className) {
    const element = document.createElement(tag);
    if (value !== undefined) element.textContent = value;
    if (className) element.className = className;
    return element;
  }
  function button(label, action) {
    const element = node("button", label);
    element.type = "button";
    element.addEventListener("click", action);
    return element;
  }
  function announce(id, message) { byId(id).textContent = message; }
  function validQuery(input, query = input.value) {
    input.setCustomValidity([...query].length > 256 ? "Enter at most 256 Unicode codepoints." : "");
    return input.reportValidity();
  }

  async function api(path, params = {}, signal) {
    const query = new URLSearchParams(params);
    const response = await fetch(path + (query.size ? "?" + query : ""), {
      signal, cache: "no-store", credentials: "omit", headers: {Accept: "application/json"},
    });
    const data = await response.json();
    if (!response.ok) {
      throw Object.assign(new Error(data.error?.message ?? "The local workspace request failed."),
        {retryable: response.status === 503});
    }
    return data;
  }

  const inspect = FolioInspect.create(api, {
    writable: () => authoring.writable(),
    read: (path, params, signal) => authoring.read(path, params, signal),
    post: (path, data) => authoring.post(path, data),
    onChanged: refreshAfterWrite,
  });
  const authoring = window.FolioAuthoring.mount(byId("authoring-content"), {
    api, inspect, onChanged: refreshAfterWrite,
    onMode: (writable, maximum) => {
      announce("workspace-access", writable ? "Authoring enabled" : "Read only");
      p3if?.setWriteAccess(writable, maximum);
    },
  });
  const p3if = window.FolioP3IF?.mount(byId("p3if-content"), {
    api, inspect, upload: authoring.importP3IF, useInInquiry: authoring.useInInquiry,
    post: authoring.post, useChangeInInquiry: authoring.useChangeInInquiry,
    onChanged: refreshAfterWrite,
  });
  if (!p3if) byId("p3if-content").append(node("p", "The P3IF workbench could not load. Refresh the page to retry.", "notice"));
  let current;
  let spatial;
  let refreshing = false;
  let refreshPending = false;
  let catalogRequest;
  let catalogQuery = "";
  let catalogPage;
  let searchRequest;

  function countGroup(title, values, empty) {
    const host = node("article");
    host.append(node("h3", title));
    if (!values.length) {
      host.append(node("p", empty, "muted"));
      return host;
    }
    const list = node("dl");
    for (const item of values) list.append(node("dt", words(item.kind)), node("dd", number(item.count)));
    host.append(list);
    return host;
  }

  function drawCorpus(data) {
    const metrics = byId("metrics");
    metrics.replaceChildren();
    for (const [title, count] of [
      ["Inquiries", data.inquiry_count], ["Documents", data.document_count],
      ["Anchors", data.anchor_count], ["Frames", data.frame_count],
    ]) {
      const item = node("div");
      item.append(node("dt", title), node("dd", number(count)));
      metrics.append(item);
    }
    const viewState = spatial?.snapshot();
    spatial?.destroy();
    spatial = window.FolioSpatial.mount(byId("spatial"), {
      points: data.documents, events: data.timeline,
      pointsTotal: data.documents_total, eventsTotal: data.timeline_total,
      onSelect: inspect,
      viewState,
    });
    const pages = byId("space-pages");
    pages.replaceChildren();
    if (data.document_offset) pages.append(button("Previous document window", () =>
      refresh(Math.max(0, data.document_offset - 500), data.timeline_offset, true)));
    if (data.next_document_offset !== null) pages.append(button("Next document window", () =>
      refresh(data.next_document_offset, data.timeline_offset, true)));
    if (data.timeline_offset) pages.append(button("Newer events", () =>
      refresh(data.document_offset, Math.max(0, data.timeline_offset - 1000), true)));
    if (data.next_timeline_offset !== null) pages.append(button("Older events", () =>
      refresh(data.document_offset, data.next_timeline_offset, true)));
    const stats = node("div", undefined, "stats-grid");
    stats.append(
      countGroup("Retained record kinds", data.record_counts, "No retained records."),
      countGroup("Assessment review states", data.assessment_review_counts, "No retained assessments."),
      countGroup("Observation states", data.observation_state_counts, "No retained observations."),
    );
    const totals = `${number(data.record_count)} canonical records · ${number(data.assessment_count)} retained assessments · ${number(data.frame_position_count)} frame positions · ${number(data.document_revision_count)} document revisions · ${number(data.inquiry_revision_count)} inquiry revisions`;
    const unresolved = data.unattributed_anchor_count + data.unattributed_assessment_count + data.missing_inquiry_document_links;
    const breakdown = byId("breakdown");
    breakdown.replaceChildren(stats, node("p", totals, "muted breakdown-note"));
    if (unresolved) breakdown.append(node("p",
      `${number(data.unattributed_anchor_count)} unattributed anchors · ${number(data.unattributed_assessment_count)} unattributed assessments · ${number(data.missing_inquiry_document_links)} declared inquiry links to unretained sources`, "notice"));
    const identity = byId("snapshot-id");
    identity.textContent = `Workspace records SHA-256 ${short(data.workspace_sha256)}…`;
    identity.title = data.workspace_sha256;
  }

  function refreshAfterWrite() {
    if (refreshing) {
      refreshPending = true;
      return;
    }
    return refresh();
  }

  async function refresh(documentOffset = current?.document_offset ?? 0, timelineOffset = current?.timeline_offset ?? 0, paging = false) {
    if (refreshing) return;
    refreshing = true;
    byId("refresh").disabled = true;
    const error = byId("workspace-error");
    try {
      let data = await api("/api/workspace", {document_offset: documentOffset, timeline_offset: timelineOffset});
      const changed = current?.workspace_sha256 !== data.workspace_sha256;
      if (changed && current && (documentOffset || timelineOffset)) data = await api("/api/workspace");
      if (changed || current.document_offset !== data.document_offset || current.timeline_offset !== data.timeline_offset) {
        drawCorpus(data);
      }
      current = data;
      error.hidden = true;
      announce("workspace-state", `Observed ${time.format(new Date())}`);
      if (paging) {
        const heading = byId("spatial").querySelector("h2");
        heading.tabIndex = -1;
        heading.focus();
      }
      if (changed) await loadCatalog(0);
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
      announce("workspace-state", current ? "Previous observation · refresh failed" : "Workspace unavailable");
    } finally {
      refreshing = false;
      byId("refresh").disabled = false;
      if (refreshPending) {
        refreshPending = false;
        void refresh();
      }
    }
  }

  function drawCatalog(data) {
    const rows = byId("catalog-rows");
    rows.replaceChildren();
    announce("catalog-status", data.entries.length
      ? `${number(data.offset + 1)}–${number(data.offset + data.entries.length)} of ${number(data.total)} retained declarations`
      : "No retained inquiries match this query.");
    for (const item of data.entries) {
      const row = node("tr");
      const title = node("th", item.name);
      title.scope = "row";
      title.append(node("span", `${item.key} · ${short(item.inquiry_id)}`, "catalog-id"));
      const revision = node("td", `v${item.version}`);
      if (item.revision_of) revision.append(node("span",
        item.revision_of_retained ? "Predecessor retained" : "Predecessor unavailable", "catalog-id"));
      const open = node("td");
      const control = button("Open inquiry", () => inspect(item.inquiry_id, "inquiry"));
      control.setAttribute("aria-label", `Open inquiry ${item.name} version ${item.version}`);
      open.append(control);
      row.append(title, revision, node("td", number(item.document_count)),
        node("td", number(item.anchor_count)), node("td", number(item.frame_count)), open);
      rows.append(row);
    }
    const pages = byId("catalog-pages");
    pages.replaceChildren();
    if (data.offset) pages.append(button("Previous inquiries", () => loadCatalog(Math.max(0, data.offset - catalogLimit), true)));
    if (data.next_offset !== null) pages.append(button("Next inquiries", () => loadCatalog(data.next_offset, true)));
  }

  async function loadCatalog(offset, paging = false) {
    catalogRequest?.abort();
    const request = new AbortController();
    catalogRequest = request;
    announce("catalog-status", "Reading inquiry declarations…");
    const params = {offset, limit: catalogLimit};
    if (catalogQuery) params.q = catalogQuery;
    try {
      let data = await api("/api/inquiries", params, request.signal);
      if (offset && catalogPage?.catalog_sha256 !== data.catalog_sha256) {
        data = await api("/api/inquiries", {...params, offset: 0}, request.signal);
      }
      if (request.signal.aborted) return;
      catalogPage = data;
      drawCatalog(data);
      if (paging) byId("catalog-status").focus();
    } catch (failure) {
      if (request.signal.aborted) return;
      byId("catalog-rows").replaceChildren();
      byId("catalog-pages").replaceChildren();
      announce("catalog-status", failure.message);
    }
  }

  function drawSearch(data, previousWindow) {
    const results = byId("search-results");
    const pages = byId("search-pages");
    results.replaceChildren();
    pages.replaceChildren();
    let message = data.scope_complete ? "All retained sources covered."
      : "This result covers a bounded portion of the workspace.";
    if (data.stop_reason === "hit_window") message = "More matching passages are available.";
    if (data.stop_reason === "replay_deadline" || data.stop_reason === "source_budget") {
      message = "The bounded source scan stopped before covering all documents.";
    }
    announce("search-status", `${number(data.hits.length)} passages on this page · ${number(data.verified_documents)} verified documents scanned · ${number(data.total_documents)} retained documents. ${message}`);
    if (data.unavailable_documents || data.documents_with_unavailable_regions) {
      results.append(node("p",
        `${number(data.unavailable_documents)} unavailable documents · ${number(data.documents_with_unavailable_regions)} scanned documents with unavailable regions.`, "notice"));
    }
    if (data.unavailable.length) {
      const details = node("details");
      details.append(node("summary",
        `Unavailable source details · ${number(data.unavailable.length)} of ${number(data.unavailable_documents)}`));
      const sources = node("ul");
      for (const item of data.unavailable) {
        const row = node("li");
        const source = button(`Inspect document ${short(item.document_id)}`, () => inspect(item.document_id));
        source.title = item.document_id;
        row.append(source, ` · ${words(item.reason)}`);
        sources.append(row);
      }
      details.append(sources);
      results.append(details);
    }
    if (current && current.workspace_sha256 !== data.workspace_sha256) {
      results.append(node("p", "Search observed a different workspace revision. Refresh the overview to align its counts.", "notice"));
    }
    for (const hit of data.hits) {
      const item = node("article", undefined, "result");
      const head = node("div", undefined, "result-header");
      head.append(node("h3", `Document ${short(hit.document_id)}`),
        button("Inspect exact passage", () => inspect(hit.document_id, "record", {start: hit.start, end: hit.end})));
      if (authoring.writable()) head.append(button("Select as anchor", () =>
        authoring.openAnchor(hit.document_id, {start: hit.start, end: hit.end}, {origin: "search"})));
      const quote = node("blockquote");
      quote.append(hit.prefix, node("mark", hit.exact), hit.suffix);
      item.append(head, quote, node("p",
        `Unicode codepoints [${number(hit.start)}, ${number(hit.end)})${hit.locators.length ? " · " + hit.locators.join(" · ") : ""}`, "muted"));
      results.append(item);
    }
    const position = {document_offset: data.document_offset, source_start: data.source_start};
    const loadPage = (params) => search(data.query, params, data.workspace_sha256, previousWindow);
    const moveWindow = (params) => search(data.query, params, data.workspace_sha256, {
      params: {...position, offset: data.offset}, previous: previousWindow,
    });
    if (data.offset) pages.append(button("Previous matches", () =>
      loadPage({...position, offset: Math.max(0, data.offset - searchLimit)})));
    else if (previousWindow) pages.append(button("Previous matches", () =>
      search(data.query, previousWindow.params, data.workspace_sha256, previousWindow.previous)));
    if (data.next_offset !== null) pages.append(button("Next matches", () =>
      loadPage({...position, offset: data.next_offset})));
    else if (data.next_match) {
      const {document_offset, source_start} = data.next_match;
      pages.append(button("Next matches", () => moveWindow({document_offset, source_start})));
    }
    else if (data.next_document_offset !== null) pages.append(button("Continue with next documents", () =>
      moveWindow({document_offset: data.next_document_offset})));
    if (data.document_offset || data.source_start) pages.append(button("Restart search", () => search(data.query)));
  }

  async function search(query, params = {}, expected, previousWindow) {
    searchRequest?.abort();
    const request = new AbortController();
    searchRequest = request;
    announce("search-status", "Searching verified source text…");
    if (expected) byId("search-status").focus();
    byId("search-results").replaceChildren();
    byId("search-pages").replaceChildren();
    try {
      const data = await api("/api/search", {q: query, limit: searchLimit, ...params}, request.signal);
      if (request.signal.aborted) return;
      if (expected && expected !== data.workspace_sha256) {
        announce("search-status", "The workspace changed since the previous search page.");
        byId("search-pages").append(button("Restart search", () => search(query)));
        return;
      }
      drawSearch(data, previousWindow);
    } catch (failure) {
      if (request.signal.aborted) return;
      announce("search-status", failure.message);
      if (failure.retryable) byId("search-pages").append(button("Retry search", () =>
        search(query, params, expected, previousWindow)));
    }
  }

  byId("refresh").addEventListener("click", () => { void refresh(); });
  byId("catalog-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = byId("catalog-query");
    if (!validQuery(input)) return;
    catalogQuery = input.value.trim();
    catalogPage = undefined;
    void loadCatalog(0);
  });
  byId("search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = byId("search-query");
    const query = byId("search-crlf").checked ? input.value.replaceAll("\n", "\r\n") : input.value;
    if (validQuery(input, query)) void search(query);
  });
  for (const id of ["catalog-query", "search-query"]) {
    byId(id).addEventListener("input", (event) => event.target.setCustomValidity(""));
  }
  byId("search-query").addEventListener("input", (event) => {
    byId("search-line-ending").hidden = !event.target.value.includes("\n");
  });
  byId("search-crlf").addEventListener("change", () => byId("search-query").setCustomValidity(""));
  byId("record-form").addEventListener("submit", (event) => {
    event.preventDefault();
    inspect(byId("record-query").value);
  });
  const navigation = [...document.querySelectorAll(".rail nav a")];
  const setSection = () => {
    const currentLink = navigation.find((link) => link.hash === location.hash) ?? navigation[0];
    for (const link of navigation) {
      if (link === currentLink) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
    if (currentLink.hash === "#p3if") p3if?.open();
  };
  window.addEventListener("hashchange", setSection);
  setSection();
  window.setInterval(() => {
    if (!document.hidden && !byId("detail").open && byId("auto-refresh").checked) void refresh();
  }, 30_000);
  void refresh();
})();
