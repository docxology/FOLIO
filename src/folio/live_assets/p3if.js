/* Local P3IF import, provenance, sparse coverage, and snapshot comparison. */
(() => {
  "use strict";

  const HASH = /^[a-f0-9]{64}$/;
  const AXES = [
    {key: "property", label: "Property", count: "properties", plural: "Properties"},
    {key: "process", label: "Process", count: "processes", plural: "Processes"},
    {key: "perspective", label: "Perspective", count: "perspectives", plural: "Perspectives"},
  ];
  const VIEWS = [...AXES, {key: "relationship", label: "Relationship", count: "relationships", plural: "Relationships"}];
  const METHODS = [{key: "analysis", label: "Analysis"}, {key: "compare", label: "Compare"}];
  const FALLBACK_LIMIT = 4 * 1024 * 1024;
  const QUERY_LIMIT = 200;
  const CHANGES_PER_PAGE = 16;
  const number = new Intl.NumberFormat().format;
  const percent = new Intl.NumberFormat(undefined, {style: "percent", maximumFractionDigits: 2}).format;

  function node(tag, value, className) {
    const element = document.createElement(tag);
    if (value !== undefined) element.textContent = value;
    if (className) element.className = className;
    return element;
  }

  function button(label, action, className) {
    const element = node("button", label, className);
    element.type = "button";
    element.addEventListener("click", action);
    return element;
  }

  function status() {
    const element = node("p", undefined, "muted p3if-status");
    element.setAttribute("role", "status");
    element.tabIndex = -1;
    return element;
  }

  function report(element, message, failed = false) {
    element.textContent = message;
    element.classList.toggle("p3if-failed", failed);
  }

  function counts(item) {
    return VIEWS.map((view) => `${number(item.counts[view.count])} ${view.plural.toLowerCase()}`).join(" · ");
  }

  function retainedFields(item) {
    const details = node("details", undefined, "p3if-fields");
    details.append(node("summary", "View retained fields"));
    details.addEventListener("toggle", () => {
      if (details.open && details.childElementCount === 1) {
        details.append(node("pre", JSON.stringify(item, null, 2)));
      }
    });
    return details;
  }

  function facts(items) {
    const list = node("dl", undefined, "p3if-facts");
    for (const [label, value] of items) {
      const detail = node("dd");
      detail.append(value);
      list.append(node("dt", label), detail);
    }
    return list;
  }

  function axisLabel(value, plural = false) {
    const item = VIEWS.find((view) => view.key === value || view.count === value);
    return item ? item[plural ? "plural" : "label"] : value;
  }

  function methodGroup(label) {
    const group = node("section", undefined, "p3if-method-group");
    group.append(node("h4", label));
    return group;
  }

  function cards(items) {
    const grid = node("div", undefined, "p3if-method-cards");
    for (const [label, details] of items) {
      const card = node("article", undefined, "p3if-method-card");
      card.append(node("h5", label), facts(details.map(([key, value]) => [key, number(value)])));
      grid.append(card);
    }
    return grid;
  }

  function coverage(data) {
    const content = node("div", undefined, "p3if-methods");
    const axes = methodGroup("Axis coverage");
    axes.append(cards(data.axes.map((item) => [axisLabel(item.axis, true), [
      ["Declared", item.total], ["Linked", item.linked], ["Unlinked", item.unlinked],
    ]])));

    const spaces = methodGroup("Declared coordinate coverage");
    spaces.append(node("p", `${number(data.relationship_count)} relationship records. Observed coordinates count distinct endpoint combinations.`, "muted"));
    const coordinates = node("div", undefined, "p3if-method-cards");
    for (const space of data.spaces) {
      const card = node("article", undefined, "p3if-method-card");
      const label = space.axes.map((axis) => axisLabel(axis)).join(" × ");
      card.append(node("h5", label), facts([
        ["Relationship records", number(space.relationships)], ["Observed coordinates", number(space.observed)],
        ["Possible coordinates", number(space.possible)], ["Unobserved coordinates", number(space.unobserved)],
      ]));
      if (space.possible) {
        const share = space.observed / space.possible;
        const value = share > 0 && share < .0001 ? "<0.01%" : percent(share);
        const meter = node("meter");
        meter.max = 1;
        meter.value = share;
        meter.setAttribute("aria-label", `Observed share for ${label}`);
        card.append(node("p", `Observed share · ${value}`, "muted"), meter);
      } else {
        card.append(node("p", "Coverage undefined for an empty coordinate space.", "muted"));
      }
      coordinates.append(card);
    }
    spaces.append(coordinates);

    const metrics = methodGroup("Metric provenance");
    metrics.append(node("p", "Missing combines omitted fields and explicit nulls. A reported zero is a declared number.", "muted"),
      cards([["Strength", data.strength], ["Confidence", data.confidence]].map(([label, metric]) => [label, [
        ["Reported", metric.reported], ["Explicit zero", metric.zero], ["Reported nonzero", metric.nonzero],
        ["Missing", metric.missing], ["Explicit null", metric.null], ["Omitted", metric.omitted],
      ]])));
    content.append(axes, spaces, metrics);
    return content;
  }

  function changeGroup(group) {
    const panel = node("details", undefined, "p3if-change-group");
    const rewired = group.modified.filter((item) => item.rewired).length;
    const summary = `${axisLabel(group.kind, true)} · ${number(group.added.length)} added · ${number(group.removed.length)} removed · ${number(group.modified.length)} modified`;
    panel.append(node("summary", rewired ? `${summary} · ${number(rewired)} rewired` : summary));
    const results = node("ul", undefined, "p3if-changes");
    const pager = node("div", undefined, "pager");
    const count = group.added.length + group.removed.length + group.modified.length;
    panel.append(node("p", `${number(group.before_total)} declarations in the baseline · ${number(group.after_total)} in the comparison`, "muted"), results, pager);

    function page(offset, focus = false) {
      const end = Math.min(offset + CHANGES_PER_PAGE, count);
      const rows = [];
      for (let index = offset; index < end; index += 1) {
        const removed = index - group.added.length;
        const modified = removed - group.removed.length;
        const item = modified >= 0 ? group.modified[modified] : null;
        const id = item ? item.id : removed >= 0 ? group.removed[removed] : group.added[index];
        const state = item ? "Modified" : removed >= 0 ? "Removed" : "Added";
        const row = node("li");
        row.append(node("strong", state), node("code", id));
        if (item) row.append(node("span", item.fields.join(", "), "muted"));
        if (item?.rewired) row.append(node("span", "Relationship endpoints changed", "muted"));
        rows.push(row);
      }
      results.replaceChildren(...rows);
      pager.replaceChildren();
      if (!count) pager.append(node("p", "All declarations match.", "muted"));
      if (count > CHANGES_PER_PAGE) {
        const position = status();
        report(position, `${number(offset + 1)}–${number(end)} of ${number(count)} changes`);
        pager.append(position);
        if (offset) pager.append(button("Previous changes", () => page(offset - CHANGES_PER_PAGE, true)));
        if (end < count) pager.append(button("Next changes", () => page(end, true)));
        if (focus) position.focus();
      }
    }

    panel.addEventListener("toggle", () => {
      if (panel.open && !pager.childElementCount && !results.childElementCount) page(0);
    });
    return panel;
  }

  function comparisonView(result, inspect) {
    const group = methodGroup("Declared changes");
    const data = result.comparison;
    const snapshots = node("div", undefined, "p3if-method-cards");
    for (const [label, id, semantic] of [
      ["Before (baseline)", result.before_import_id, data.before_sha256],
      ["After (comparison)", result.after_import_id, data.after_sha256],
    ]) {
      const card = node("article", undefined, "p3if-method-card");
      card.append(node("h5", label), facts([
        ["Import ID", node("code", id)], ["Interchange SHA-256", node("code", semantic)],
      ]), button(`Inspect ${label} import`, () => inspect(id)));
      snapshots.append(card);
    }
    group.append(snapshots);
    if (data.before_sha256 === data.after_sha256) {
      group.append(node("p", "Both imports have the same canonical interchange identity.", "muted"));
    }
    if (data.framework_fields.length) {
      group.append(node("p", `Changed framework fields · ${data.framework_fields.join(", ")}`));
    }
    for (const item of data.groups) group.append(changeGroup(item));
    return group;
  }

  function mount(host, {api, inspect, upload, useInInquiry, post, useChangeInInquiry, onChanged}) {
    const importArea = node("section", undefined, "p3if-import");
    const importTitle = node("h3", "Import a framework");
    const mode = node("p", "Checking authoring access…", "muted");
    const form = node("form");
    const label = node("label", "P3IF JSON file", "p3if-file");
    const file = node("input");
    file.type = "file";
    file.accept = ".json,application/json";
    file.required = true;
    label.append(file);
    const preview = node("button", "Preview framework");
    preview.type = "submit";
    const actions = node("div", undefined, "p3if-actions");
    const save = button("Retain framework", () => void publish(), "p3if-primary");
    save.hidden = true;
    actions.append(preview, save);
    const intakeStatus = status();
    const previewPanel = node("div", undefined, "p3if-preview");
    previewPanel.hidden = true;
    form.append(label, actions, intakeStatus, previewPanel);
    form.hidden = true;
    importArea.append(importTitle, mode, form);

    const panes = node("div", undefined, "p3if-workspace");
    const library = node("section", undefined, "p3if-library");
    const libraryHead = node("div", undefined, "p3if-heading");
    const libraryStatus = status();
    report(libraryStatus, "Load the local framework library to browse retained imports.");
    const libraryList = node("ul", undefined, "p3if-library-list");
    const libraryPages = node("div", undefined, "pager");
    const refresh = button("Refresh", () => void loadLibrary(0, [], true));
    refresh.setAttribute("aria-label", "Refresh P3IF frameworks");
    libraryHead.append(node("h3", "Retained frameworks"), refresh);
    library.append(libraryHead, libraryStatus, libraryList, libraryPages);

    const detail = node("section", undefined, "p3if-detail");
    const detailHead = node("div", undefined, "p3if-detail-head");
    const detailStatus = status();
    const detailRows = node("div", undefined, "p3if-rows");
    const detailPages = node("div", undefined, "pager");
    detail.append(detailHead, detailStatus, detailRows, detailPages);
    detail.hidden = true;
    panes.append(library, detail);
    host.replaceChildren(importArea, panes);

    let maximum = FALLBACK_LIMIT;
    let writable = false;
    let opened = false;
    let selected;
    let previewed;
    let previewRequest;
    let publishing = false;
    let libraryRequest;
    let detailRequest;
    let entries = [];
    let entry;
    let selectedId = "";
    let axis = "property";
    let query = "";

    function controls() {
      preview.disabled = publishing || !selected || Boolean(previewRequest);
      save.hidden = !previewed;
      save.disabled = !writable || publishing || !previewed;
      file.disabled = publishing;
    }

    function setWriteAccess(allowed, limit) {
      writable = allowed;
      if (Number.isSafeInteger(limit) && limit > 0) maximum = limit;
      form.hidden = !allowed;
      report(mode, allowed
        ? `Choose a local version 1 interchange file up to ${number(maximum)} bytes. Preview validates it before retention.`
        : "Launch the local dashboard in authoring mode to retain a framework.");
      controls();
      if (entry) drawDetailHead(entry);
    }

    function clearIntake() {
      previewRequest?.abort();
      previewRequest = undefined;
      previewed = undefined;
      previewPanel.hidden = true;
      previewPanel.replaceChildren();
      report(intakeStatus, "");
      controls();
    }

    function sizeAllowed(source) {
      if (!source || source.size === 0 || source.size > maximum) {
        report(intakeStatus, `Choose a nonempty interchange file up to ${number(maximum)} bytes.`, true);
        return false;
      }
      return true;
    }

    file.addEventListener("change", () => {
      selected = file.files[0];
      clearIntake();
      if (selected) sizeAllowed(selected);
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (writable && !publishing && !previewRequest && sizeAllowed(selected)) void validate();
    });

    async function validate() {
      clearIntake();
      const source = selected;
      const request = new AbortController();
      previewRequest = request;
      controls();
      report(intakeStatus, "Validating the selected file…");
      try {
        const result = await upload(source, {preview: true, signal: request.signal});
        if (request.signal.aborted || source !== selected) return;
        previewed = result;
        previewPanel.replaceChildren(node("h4", result.name), node("p", counts(result)),
          facts([
            ["P3IF framework ID", node("code", result.framework_id)],
            ["Interchange SHA-256", node("code", result.semantic_sha256)],
            ["Original file SHA-256", node("code", result.source_sha256)],
          ]));
        if (result.frames.length) {
          const projected = result.frames.map((frame) =>
            `${number(frame.position_count)} ${frame.axis} positions`).join(" · ");
          previewPanel.append(node("p", `Projected frames · ${projected}`, "muted"));
        }
        previewPanel.hidden = false;
        report(intakeStatus, "Valid preview. Retain this file to add its source and projected frames.");
      } catch (failure) {
        if (!request.signal.aborted) report(intakeStatus, failure.message, true);
      } finally {
        if (previewRequest === request) {
          previewRequest = undefined;
          controls();
        }
      }
    }

    async function publish() {
      if (!writable || !previewed || publishing) return;
      publishing = true;
      controls();
      report(intakeStatus, "Retaining the exact file and projected frames…");
      try {
        const result = await upload(selected, {preview: false});
        if (!HASH.test(result.import_id) || result.source_sha256 !== previewed.source_sha256) {
          throw new Error("The retention receipt did not match the preview. Refresh retained frameworks.");
        }
        selected = undefined;
        file.value = "";
        clearIntake();
        report(intakeStatus, `Framework retained · ${result.name}`);
        await loadLibrary(0, []);
        await openFramework(result.import_id, true);
        await onChanged();
      } catch (failure) {
        report(intakeStatus, failure.message, true);
      } finally {
        publishing = false;
        controls();
      }
    }

    function showLibrary() {
      const list = entries.map((item) => {
        const row = node("li");
        const select = button(item.name, () => void openFramework(item.import_id, true), "p3if-library-choice");
        select.setAttribute("aria-label", `Open framework ${item.name} · ${item.import_id.slice(0, 12)}`);
        if (selectedId === item.import_id) select.setAttribute("aria-current", "true");
        select.append(node("span", item.framework_id, "p3if-library-key"));
        row.append(select);
        return row;
      });
      libraryList.replaceChildren(...list);
    }

    function paging(host, data, length, offsets, noun, load) {
      host.replaceChildren();
      if (offsets.length) {
        const previous = offsets.at(-1);
        host.append(button(`Previous ${noun}`, () => void load(previous, offsets.slice(0, -1), true)));
      }
      if (Number.isInteger(data.next_offset)) {
        host.append(button(`Next ${noun}`, () => void load(data.next_offset, [...offsets, data.offset], true)));
      }
      return length ? `${number(data.offset + 1)}–${number(data.offset + length)} of ${number(data.total)} ${noun}` : "";
    }

    async function loadLibrary(offset, offsets, focus = false) {
      opened = true;
      libraryRequest?.abort();
      const request = new AbortController();
      libraryRequest = request;
      report(libraryStatus, "Loading retained frameworks…");
      libraryList.setAttribute("aria-busy", "true");
      libraryPages.replaceChildren();
      try {
        const data = await api("/api/p3if", {offset}, request.signal);
        if (request.signal.aborted) return;
        entries = data.entries;
        if (!entries.length && offset) {
          await loadLibrary(0, [], focus);
          return;
        }
        showLibrary();
        report(libraryStatus, paging(libraryPages, data, entries.length, offsets, "frameworks", loadLibrary)
          || "No frameworks retained.");
      } catch (failure) {
        if (!request.signal.aborted) {
          entries = [];
          showLibrary();
          report(libraryStatus, failure.message, true);
          libraryPages.append(button("Retry framework list", () => void loadLibrary(offset, offsets, true)));
        }
      } finally {
        if (!request.signal.aborted) {
          libraryList.removeAttribute("aria-busy");
          if (focus) libraryStatus.focus();
        }
      }
    }

    function browse(nextAxis, search = "") {
      axis = nextAxis;
      query = search;
      if (entry) drawDetailHead(entry);
      void loadDetails(0, [], true);
    }

    function drawDetailHead(item) {
      const title = node("h3", item.name, "p3if-detail-title");
      const identity = node("code", item.framework_id, "p3if-library-key");
      const summary = node("div", undefined, "p3if-records");
      const links = node("div", undefined, "p3if-actions");
      if (HASH.test(item.import_id)) links.append(button("Inspect import", () => inspect(item.import_id)));
      if (HASH.test(item.document_id)) links.append(button("Inspect source document", () => inspect(item.document_id)));
      if (writable && item.frames.length) links.append(button("Use frames in inquiry", () => useInInquiry(item), "p3if-primary"));
      const provenance = node("details", undefined, "p3if-fields");
      const frameLinks = node("ul", undefined, "p3if-frame-links");
      for (const frame of item.frames) {
        const dimension = AXES.find((candidate) => candidate.key === frame.axis);
        const row = node("li");
        row.append(button(`Inspect ${dimension?.label ?? frame.axis} frame`, () => inspect(frame.frame_id)),
          node("code", frame.frame_id));
        frameLinks.append(row);
      }
      provenance.append(node("summary", "Source identity and projected frames"),
        facts([
          ["P3IF framework ID", node("code", item.framework_id)],
          ["Interchange SHA-256", node("code", item.semantic_sha256)],
          ["Original file SHA-256", node("code", item.source_sha256)],
        ]));
      if (item.frames.length) provenance.append(frameLinks);
      else provenance.append(node("p", "This import has no projected frames.", "muted"));
      summary.append(links, provenance);

      const filters = node("div", undefined, "p3if-views");
      filters.setAttribute("role", "group");
      filters.setAttribute("aria-label", "P3IF framework views");
      for (const view of VIEWS) {
        const control = button(`${view.plural} · ${number(item.counts[view.count])}`, () => browse(view.key));
        control.setAttribute("aria-pressed", String(axis === view.key));
        filters.append(control);
      }
      for (const method of METHODS) {
        const control = button(method.label, () => browse(method.key));
        control.setAttribute("aria-pressed", String(axis === method.key));
        filters.append(control);
      }
      const searchForm = node("form", undefined, "p3if-search");
      const searchLabel = node("label", "Filter this view");
      const input = node("input");
      input.type = "search";
      input.value = query;
      input.maxLength = QUERY_LIMIT * 2;
      input.addEventListener("input", () => input.setCustomValidity(""));
      searchLabel.append(input);
      const searchButton = node("button", "Filter");
      searchButton.type = "submit";
      searchForm.append(searchLabel, searchButton);
      if (query) searchForm.append(button("Clear filter", () => browse(axis)));
      searchForm.addEventListener("submit", (event) => {
        event.preventDefault();
        input.setCustomValidity([...input.value].length > QUERY_LIMIT
          ? `Enter at most ${QUERY_LIMIT} Unicode codepoints.` : "");
        if (!input.reportValidity()) return;
        browse(axis, input.value.trim());
      });
      detailHead.replaceChildren(title, identity);
      if (item.description) detailHead.append(node("p", item.description, "p3if-description"));
      detailHead.append(summary, filters);
      if (VIEWS.some((view) => view.key === axis)) detailHead.append(searchForm);
      if (axis === "relationship") detailHead.append(node("p",
        "Only declared relationships are listed. Strength and confidence are imported values.", "muted"));
    }

    function entity(item) {
      const row = node("article", undefined, "p3if-row");
      const heading = node("div", undefined, "p3if-row-heading");
      heading.append(node("h4", item.name), node("span", item.domain, "p3if-domain"));
      row.append(heading, node("code", item.id, "p3if-row-id"));
      if (item.description) row.append(node("p", item.description, "p3if-description"));
      row.append(retainedFields(item));
      return row;
    }

    function relationship(item) {
      const row = node("article", undefined, "p3if-row p3if-relationship");
      const heading = node("div", undefined, "p3if-row-heading");
      heading.append(node("h4", "Declared relationship"), node("code", item.id, "p3if-row-id"));
      const endpoints = node("dl", undefined, "p3if-endpoints");
      for (const {key, label} of AXES) {
        const id = item[key + "_id"];
        const pair = node("div");
        const endpoint = node("dd");
        if (id === null || id === undefined) {
          endpoint.append(node("span", "Unspecified", "muted"));
        } else {
          const jump = button(id, () => browse(key, id));
          jump.setAttribute("aria-label", `Browse ${label.toLowerCase()} ${id}`);
          endpoint.append(jump);
        }
        pair.append(node("dt", label), endpoint);
        endpoints.append(pair);
      }
      const measures = node("p", undefined, "p3if-weights");
      for (const key of ["strength", "confidence"]) {
        const value = Number.isFinite(item[key]) ? String(item[key])
          : item[key] === null ? "Unspecified (explicit null)" : "Unspecified (omitted)";
        measures.append(node("span", `Declared ${key} · ${value}`));
      }
      row.append(heading, endpoints, measures, retainedFields(item));
      return row;
    }

    function beginDetailRequest() {
      detailRequest?.abort();
      const request = new AbortController();
      detailRequest = request;
      return request;
    }

    function showCompare(focus) {
      detailRequest?.abort();
      detailRows.removeAttribute("aria-busy");
      detailPages.replaceChildren();
      report(detailStatus, "Choose a second retained snapshot to compare with this baseline.");
      if (focus) detailStatus.focus();
      const baseline = entry;
      const panel = methodGroup("Compare retained snapshots");
      const form = node("form", undefined, "p3if-search");
      const label = node("label", "After (comparison) snapshot");
      const select = node("select");
      label.append(select);
      const compare = node("button", "Compare snapshots", "p3if-primary");
      compare.type = "submit";
      compare.disabled = true;
      const peersStatus = status();
      const peersPages = node("div", undefined, "pager");
      const resultStatus = status();
      const results = node("div");
      form.append(label, compare);
      panel.append(facts([["Before (baseline) import ID", node("code", baseline.import_id)]]),
        form, peersStatus, peersPages, resultStatus, results);
      detailRows.replaceChildren(panel);
      let peers = new Map();

      async function loadPeers(offset, offsets, moveFocus = false) {
        const request = beginDetailRequest();
        select.disabled = compare.disabled = true;
        report(peersStatus, "Finding retained snapshots of this framework…");
        report(resultStatus, "");
        results.replaceChildren();
        peersPages.replaceChildren();
        try {
          const page = await api("/api/p3if", {framework_id: baseline.framework_id, offset}, request.signal);
          if (request.signal.aborted) return;
          const candidates = page.entries.filter((item) => item.import_id !== baseline.import_id
            && item.framework_id === baseline.framework_id && HASH.test(item.import_id));
          peers = new Map(candidates.map((item) => [item.import_id, item]));
          const placeholder = node("option", "Select a snapshot");
          placeholder.value = "";
          select.replaceChildren(placeholder);
          for (const item of candidates) {
            const option = node("option", `${item.name} · ${item.import_id.slice(0, 12)}`);
            option.value = item.import_id;
            select.append(option);
          }
          select.value = "";
          paging(peersPages, page, page.entries.length, offsets, "snapshots", loadPeers);
          const message = candidates.length ? `${number(candidates.length)} comparable snapshots on this page.`
            : page.total > 1 ? "Other pages may contain comparable snapshots."
            : "Retain another snapshot with this framework ID to compare versions.";
          report(peersStatus, message);
        } catch (failure) {
          if (!request.signal.aborted) {
            peers.clear();
            select.replaceChildren();
            report(peersStatus, failure.message, true);
            peersPages.append(button("Retry snapshot list", () => void loadPeers(offset, offsets, true)));
          }
        } finally {
          if (!request.signal.aborted) {
            select.disabled = !peers.size;
            if (moveFocus) peersStatus.focus();
          }
        }
      }

      async function compareSelected() {
        const target = peers.get(select.value);
        if (!target) return;
        const request = beginDetailRequest();
        select.disabled = compare.disabled = true;
        report(resultStatus, "Comparing exact retained snapshots…");
        results.replaceChildren();
        try {
          const result = await api(`/api/p3if-compare/${baseline.import_id}`, {against: target.import_id}, request.signal);
          if (request.signal.aborted) return;
          const data = result.comparison;
          if (result.before_import_id !== baseline.import_id || result.after_import_id !== target.import_id
              || data.framework_id !== baseline.framework_id || data.before_sha256 !== baseline.semantic_sha256
              || data.after_sha256 !== target.semantic_sha256) {
            throw new Error("The comparison did not match the selected snapshot identities. Refresh the workbench and retry.");
          }
          const transitionHost = node("div");
          results.replaceChildren(transitionHost, comparisonView(result, inspect));
          report(resultStatus, "Comparison ready.");
          void showTransition(transitionHost, baseline, target, request.signal);
        } catch (failure) {
          if (!request.signal.aborted) report(resultStatus, failure.message, true);
        } finally {
          if (!request.signal.aborted) {
            select.disabled = compare.disabled = false;
            resultStatus.focus();
          }
        }
      }

      select.addEventListener("change", () => {
        detailRequest?.abort();
        compare.disabled = !peers.has(select.value);
        report(resultStatus, "");
        results.replaceChildren();
      });
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!compare.disabled) void compareSelected();
      });
      void loadPeers(0, []);
    }

    async function showTransition(host, baseline, target, signal) {
      const progress = status();
      report(progress, "Loading snapshot views…");
      host.replaceChildren(progress);
      try {
        const result = await api(`/api/p3if-transition/${baseline.import_id}`, {against: target.import_id}, signal);
        if (signal.aborted) return;
        const data = result.transition;
        if (result.before_import_id !== baseline.import_id || result.after_import_id !== target.import_id
            || data.framework_id !== baseline.framework_id || data.before_sha256 !== baseline.semantic_sha256
            || data.after_sha256 !== target.semantic_sha256) {
          throw new Error("The snapshot views did not match the selected snapshot identities.");
        }
        if (!window.FolioP3IFTransition) throw new Error("The snapshot view controls could not load.");
        host.replaceChildren();
        const explorer = window.FolioP3IFTransition.mount(host, {
          result, api, post, inspect, canWrite: () => writable, useInInquiry: useChangeInInquiry, onChanged, signal,
        });
        signal.addEventListener("abort", () => explorer?.destroy(), {once: true});
      } catch (failure) {
        if (signal.aborted) return;
        report(progress, failure.message, true);
        host.replaceChildren(progress, button("Retry snapshot views", () => void showTransition(host, baseline, target, signal)));
      }
    }

    async function loadDetails(offset, offsets, focus = false) {
      if (axis === "compare") {
        showCompare(focus);
        return;
      }
      const request = beginDetailRequest();
      const identity = selectedId;
      const selectedAxis = axis;
      detailRows.setAttribute("aria-busy", "true");
      detailRows.replaceChildren();
      detailPages.replaceChildren();
      report(detailStatus, "Loading framework view…");
      if (focus) detailStatus.focus();
      try {
        if (selectedAxis === "analysis") {
          const result = await api(`/api/p3if-analysis/${identity}`, {}, request.signal);
          if (request.signal.aborted) return;
          if (result.import_id !== identity || result.analysis.framework_id !== entry.framework_id
              || result.analysis.semantic_sha256 !== entry.semantic_sha256) {
            throw new Error("The analysis did not match the selected snapshot identity. Refresh the workbench and retry.");
          }
          detailRows.replaceChildren(coverage(result.analysis));
          report(detailStatus, "Analysis ready.");
          return;
        }
        const params = {axis: selectedAxis, offset};
        if (query) params.q = query;
        const data = await api(`/api/p3if/${identity}`, params, request.signal);
        if (request.signal.aborted) return;
        if (entry?.import_id !== data.import_id) {
          entry = data;
          drawDetailHead(data);
        }
        detailRows.replaceChildren(...data.items.map(selectedAxis === "relationship" ? relationship : entity));
        const noun = VIEWS.find((view) => view.key === selectedAxis).plural.toLowerCase();
        report(detailStatus, paging(detailPages, data, data.items.length, offsets, noun, loadDetails)
          || (query ? "No matches for this filter." : `No declared ${noun}.`));
      } catch (failure) {
        if (!request.signal.aborted) {
          report(detailStatus, failure.message, true);
          detailPages.append(button("Retry framework view", () => void loadDetails(offset, offsets, true)));
        }
      } finally {
        if (!request.signal.aborted) detailRows.removeAttribute("aria-busy");
      }
    }

    async function openFramework(identity, focus = false) {
      if (!HASH.test(identity)) return;
      selectedId = identity;
      axis = "property";
      query = "";
      entry = undefined;
      detail.hidden = false;
      detailHead.replaceChildren();
      showLibrary();
      await loadDetails(0, [], focus);
    }

    return {setWriteAccess, open() { if (!opened) void loadLibrary(0, []); }};
  }

  window.FolioP3IF = Object.freeze({mount});
})();
