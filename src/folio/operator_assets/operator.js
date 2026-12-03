(() => {
  "use strict";
  const byId = (id) => document.getElementById(id);
  const number = new Intl.NumberFormat("en").format;
  const labels = {
    stateLabels: {
      observed: "Observed", not_observed: "Not observed", not_assessed: "Not assessed",
      no_assessment: "No assessment", conflicting: "Conflict", ambiguous: "Ambiguous",
      historical_only: "Historical only", abstained: "Abstained", not_applicable: "Not applicable",
      undetermined: "Undetermined", unavailable: "Unavailable", mismatch: "Citation mismatch",
    },
    queueLabels: {
      source_problem: "Source problem", ambiguous_judgment: "Ambiguous judgment",
      selected_unassessed: "Selected, unassessed", unselected_text: "Outside verified selection",
      action_review: "Action review", outcome_history: "Recorded outcome",
    },
  };
  const citation = {
    verified: "Verified", unavailable: "Unavailable", mismatch: "Mismatch", unchecked: "Unchecked",
  };

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function option(select, value, label) {
    const item = node("option", label);
    item.value = value;
    select.append(item);
  }

  function notice(container, message) {
    container.replaceChildren(node("p", message, "notice"));
  }

  function pager(container, total, size, page, label, change) {
    container.replaceChildren();
    if (total === 0) return;
    const pages = Math.ceil(total / size);
    const start = page * size;
    const status = node("span", `${number(start + 1)}–${number(Math.min(start + size, total))} of ${number(total)} ${label}`);
    status.tabIndex = -1;
    status.setAttribute("role", "status");
    container.append(status);
    if (pages <= 1) return;
    for (const [direction, title, index] of [["previous", "Previous", page - 1], ["next", "Next", page + 1]]) {
      const button = node("button", title);
      button.type = "button";
      button.dataset.direction = direction;
      button.setAttribute("aria-label", `${title} page of ${label}`);
      button.disabled = index < 0 || index >= pages;
      button.addEventListener("click", () => {
        change(index);
        const replacement = container.querySelector(`[data-direction="${direction}"]:not(:disabled)`);
        (replacement || container.querySelector("[role=status]"))?.focus();
      });
      container.append(button);
    }
  }

  function metrics(container, rows) {
    container.replaceChildren(...rows.map(([name, value]) => {
      const group = node("div");
      group.append(node("dt", name), node("dd", number(value)));
      return group;
    }));
  }

  function scopeMatcher(frame, source) {
    return (item) => (!frame || !item.frame_id || item.frame_id === frame)
      && (!source || item.document_id === source);
  }

  function chartRows(positions, frames, positionLabels) {
    const grouped = new Map();
    for (const position of positions) {
      const key = JSON.stringify([position.frame_id, position.position_key]);
      let row = grouped.get(key);
      if (!row) {
        const frame = frames.get(position.frame_id);
        row = {
          frameId: position.frame_id, positionKey: position.position_key,
          frameLabel: frame?.label ?? "Unavailable frame",
          positionLabel: positionLabels.get(position.frame_id)?.get(position.position_key)
            ?? position.position_key,
          total: 0, states: new Map(),
        };
        grouped.set(key, row);
      }
      row.total += position.total_cells;
      for (const state of position.states) {
        row.states.set(state.status, (row.states.get(state.status) ?? 0) + state.count);
      }
    }
    return [...grouped.values()];
  }

  function renderPolicies(snapshot) {
    const host = byId("policies");
    host.append(node("p", "Policy targets describe editorial intention for the whole snapshot. Denominators apply to each comparison.", "subtext"));
    if (!snapshot.policies.length) {
      host.append(node("p", "No policy comparison belongs to this snapshot."));
    }
    for (const policy of snapshot.policies) {
      const block = node("article", undefined, "detail");
      block.append(node("h3", policy.name));
      block.append(node("p", policy.policy_id, "source-id"));
      if (!policy.available) block.append(node("p", "Comparison unavailable"));
      for (const reason of policy.reasons) block.append(node("p", reason, "subtext"));
      for (const target of policy.targets) {
        const actual = target.actual === null ? "unavailable" : target.actual.toFixed(3);
        block.append(node("p", `${target.position_key} · target ${target.target.toFixed(3)} · actual ${actual} · denominator ${number(target.denominator)}`));
      }
      host.append(block);
    }
  }

  function start(snapshot) {
    const data = snapshot.analytics;
    const frames = new Map(data.frames.map((item) => [item.id, item]));
    const positionLabels = new Map(data.frames.map((frame) => [
      frame.id, new Map(frame.positions.map((position) => [position.key, position.label])),
    ]));
    const sources = new Map(data.documents.map((item) => [item.id, item]));
    const inspector = createInspector(snapshot, labels);
    const frameFilter = byId("frame-filter");
    const sourceFilter = byId("source-filter");
    const queueFilter = byId("queue-filter");
    const reset = byId("reset-filters");
    let chartPage = 0;
    let queuePage = 0;
    let sourcePage = 0;
    let selected;

    document.title = `FOLIO · ${snapshot.inquiry.name}`;
    byId("inquiry-name").textContent = snapshot.inquiry.name;
    byId("inquiry-question").textContent = snapshot.inquiry.question;
    for (const item of data.frames) option(frameFilter, item.id, item.label);
    for (const item of data.documents) option(sourceFilter, item.id, item.label);
    for (const [key, text] of Object.entries(labels.queueLabels)) option(queueFilter, key, text);

    const rail = byId("snapshot-counts");
    for (const [title, count] of [["Sources", data.documents.length], ["Passages", data.passages.length], ["Cells", data.cells.length]]) {
      rail.append(node("dt", title), node("dd", number(count)));
    }
    const notes = byId("snapshot-notes");
    notes.append(node("p", `Inquiry ${data.inquiry_id}`, "source-id"));
    notes.append(node("p", `Version ${snapshot.inquiry.version} · ${snapshot.inquiry.key}`));
    if (snapshot.inquiry.revision_of) notes.append(node("p", `Revision of ${snapshot.inquiry.revision_of}`));
    for (const issue of snapshot.issues) notes.append(node("p", issue, "notice"));
    if (data.actions.length) {
      notes.append(node("h3", "Accountable actions"));
      for (const action of data.actions) {
        notes.append(node("p", `${action.id} · ${action.status} · ${citation[action.citation_eligibility]} · ${number(action.verified_outcome_count)} of ${number(action.outcome_count)} outcomes verified`, "subtext"));
      }
    }
    renderPolicies(snapshot);

    function showChart() {
      renderStateChart({
        rows: selected.rows, page: chartPage, stateLabels: labels.stateLabels,
        onPage: (page) => { chartPage = page; showChart(); },
        open: (row, status, trigger) => inspector.cells(
          row, status, selected.cells.filter((cell) => cell.frame_id === row.frameId
            && cell.position_key === row.positionKey && cell.status === status), trigger,
        ),
      });
    }

    function showQueue() {
      const host = byId("queue-items");
      const category = queueFilter.value;
      const items = selected.queue.filter((item) => category === "open"
        ? item.category !== "outcome_history" : !category || item.category === category);
      const size = 5;
      host.replaceChildren();
      byId("queue-total").textContent = `${number(items.length)} items`;
      if (!items.length) notice(host, "No review items match this scope and category.");
      for (const item of items.slice(queuePage * size, (queuePage + 1) * size)) {
        const button = node("button", undefined, "queue-item");
        button.type = "button";
        const swatch = node("span", undefined, "swatch");
        swatch.dataset.state = item.category;
        swatch.setAttribute("aria-hidden", "true");
        const content = node("span");
        const context = sources.get(item.document_id)?.label ?? frames.get(item.frame_id)?.label;
        const description = [labels.queueLabels[item.category], context,
          item.intervals ? `${number(item.intervals)} intervals` : null].filter(Boolean).join(" · ");
        content.append(node("strong", item.title), node("span", description, "subtext"));
        const arrow = node("span", "›", "arrow");
        arrow.setAttribute("aria-hidden", "true");
        button.append(swatch, content, arrow);
        button.addEventListener("click", () => inspector.queue(item, button));
        host.append(button);
      }
      pager(byId("queue-pages"), items.length, size, queuePage, "review items", (page) => {
        queuePage = page;
        showQueue();
      });
    }

    function showSources() {
      const host = byId("source-rows");
      const size = 8;
      host.replaceChildren();
      if (!selected.documents.length) {
        const row = node("tr");
        const cell = node("td", "No sources match this scope.");
        cell.colSpan = 4;
        row.append(cell);
        host.append(row);
      }
      for (const source of selected.documents.slice(sourcePage * size, (sourcePage + 1) * size)) {
        const row = node("tr");
        const name = node("th");
        name.scope = "row";
        const button = node("button", source.label, "source-link");
        button.type = "button";
        const passages = selected.passages.filter((item) => item.document_id === source.id);
        const gaps = selected.gaps.filter((item) => item.document_id === source.id);
        const knownGaps = gaps.filter((gap) => gap.source_available);
        const withGaps = knownGaps.filter((gap) => gap.selected_unassessed?.intervals || gap.outside_selected?.intervals);
        const gapText = !gaps.length ? "No selected positions"
          : !knownGaps.length ? "Unavailable"
            : `${number(withGaps.length)} of ${number(knownGaps.length)} measured${knownGaps.length !== gaps.length ? ` · ${number(gaps.length - knownGaps.length)} unavailable` : ""}`;
        button.addEventListener("click", () => inspector.source(source, gaps, passages, button));
        name.append(button, node("span", source.id.slice(0, 12), "source-id"));
        row.append(name, node("td", citation[source.citation_eligibility]),
          node("td", number(passages.length)), node("td", gapText));
        host.append(row);
      }
      pager(byId("source-pages"), selected.documents.length, size, sourcePage, "sources", (page) => {
        sourcePage = page;
        showSources();
      });
    }

    function refresh() {
      const frame = frameFilter.value;
      const source = sourceFilter.value;
      const matches = scopeMatcher(frame, source);
      const cells = data.cells.filter(matches);
      const passages = data.passages.filter((item) => !source || item.document_id === source);
      const queue = data.queue.filter(matches);
      selected = {
        cells, passages, queue, gaps: data.gaps.filter(matches),
        documents: data.documents.filter((item) => !source || item.id === source),
        rows: chartRows(data.positions.filter(matches), frames, positionLabels),
      };
      metrics(byId("metrics"), [
        ["Selected passages", passages.length], ["Assessment cells", cells.length],
        ["Verified citations", passages.filter((item) => item.citation_eligibility === "verified").length],
        ["Open queue items", queue.filter((item) => item.category !== "outcome_history").length],
      ]);
      byId("scope-status").textContent = `${number(cells.length)} cells and ${number(passages.length)} passages in the filtered scope`;
      reset.hidden = !frame && !source;
      showChart();
      showQueue();
      showSources();
    }

    function scopeChanged() {
      chartPage = queuePage = sourcePage = 0;
      refresh();
    }

    frameFilter.addEventListener("change", scopeChanged);
    sourceFilter.addEventListener("change", scopeChanged);
    queueFilter.addEventListener("change", () => { queuePage = 0; showQueue(); });
    reset.addEventListener("click", () => {
      frameFilter.value = sourceFilter.value = "";
      scopeChanged();
      frameFilter.focus();
    });
    const navigation = [...document.querySelectorAll(".rail nav a")];
    function markSection() {
      const active = navigation.find((link) => link.hash === location.hash) ?? navigation[0];
      for (const link of navigation) {
        if (link === active) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      }
    }
    window.addEventListener("hashchange", markSection);
    markSection();
    refresh();
  }

  try {
    start(JSON.parse(byId("folio-operator-data").textContent));
  } catch (error) {
    byId("load-error").hidden = false;
    console.error("Unable to initialize the FOLIO operator dashboard", error);
  }
})();
