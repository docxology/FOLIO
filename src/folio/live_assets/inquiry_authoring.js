/* Inquiry authoring uses retained record IDs and the caller's local API. */
(() => {
  "use strict";

  const HASH = /^[a-f0-9]{64}$/;
  const TYPES = {
    document: {title: "Documents", noun: "documents", limit: 200},
    anchor: {title: "Passages", noun: "passages", limit: 200},
    frame: {title: "Frames", noun: "frames", limit: 30},
  };
  const SCOPE_FIELDS = [
    ["domain", "Domain"], ["scale", "Scale"], ["time", "Time"],
    ["population", "Population"], ["purpose", "Purpose"],
  ];
  const MAX_CELLS = 10_000;
  const number = new Intl.NumberFormat().format;
  let instance = 0;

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

  function input(name, label, {rows = 0, maximum = 4096, required = true} = {}) {
    const wrapper = node("label", undefined, "inquiry-author-field");
    const control = node(rows ? "textarea" : "input");
    if (rows) control.rows = rows;
    control.name = name;
    control.required = required;
    control.maxLength = maximum;
    if (required) control.addEventListener("input", () => control.setCustomValidity(""));
    wrapper.append(node("span", label), control);
    return {wrapper, control};
  }

  function formGroup(title, description) {
    const fieldset = node("fieldset", undefined, "inquiry-author-group");
    fieldset.append(node("legend", title), node("p", description, "muted"));
    return fieldset;
  }

  function picker(kind, prefix, choose, go) {
    const config = TYPES[kind];
    const panel = node("section", undefined, "inquiry-author-picker");
    const title = node("h3", config.title);
    title.id = `${prefix}-${kind}`;
    panel.setAttribute("aria-labelledby", title.id);
    const rows = node("div", undefined, "inquiry-author-choices");
    rows.setAttribute("role", "group");
    rows.setAttribute("aria-labelledby", title.id);
    const pager = node("div", undefined, "inquiry-author-page");
    const status = node("p", undefined, "muted inquiry-author-page-status");
    status.setAttribute("role", "status");
    status.tabIndex = -1;
    const previous = button("Previous", () => go(kind, "previous"));
    const next = button("Next", () => go(kind, "next"));
    previous.setAttribute("aria-label", `Previous ${config.noun}`);
    next.setAttribute("aria-label", `Next ${config.noun}`);
    pager.append(previous, next);
    const selectedTitle = node("summary");
    const selected = node("details", undefined, "inquiry-author-selected");
    const selection = node("ul");
    selected.append(selectedTitle, selection);
    const selector = kind === "anchor" ? node("label", undefined, "inquiry-author-anchor-source") : null;
    const source = selector ? node("select") : null;
    if (selector) selector.append(node("span", "Source for passage choices"), source);
    panel.append(title);
    if (selector) panel.append(selector);
    panel.append(rows, status, pager, selected);

    const view = {
      panel, source, rows, status, previous, next, selected, selectedTitle, selection,
      offsets: [], page: null, pending: 0, loading: false, choices: new Map(), checks: new Map(),
      renderPage(entries, selectedRows) {
        view.choices = new Map(entries.map((item) => [item.id, item]));
        view.checks = new Map();
        rows.replaceChildren();
        for (const row of entries) {
          const line = node("label", undefined, "inquiry-author-choice");
          const check = node("input");
          check.type = "checkbox";
          check.checked = selectedRows.has(row.id);
          check.addEventListener("change", () => {
            check.checked = choose(kind, row, check.checked);
          });
          const description = node("span", undefined, "inquiry-author-choice-text");
          description.append(node("strong", displayName(kind, row)), node("code", row.id));
          if (kind === "frame" && Number.isInteger(row.position_count)) {
            const version = Number.isInteger(row.version) ? `Version ${number(row.version)} · ` : "";
            description.append(node("span",
              `${version}${number(row.position_count)} positions`, "muted"));
          }
          if (kind === "anchor" && typeof row.exact === "string") {
            description.append(node("span", row.exact, "inquiry-author-excerpt"));
            if (row.preview_truncated) description.append(node("span", "Preview clipped", "muted"));
          }
          line.append(check, description);
          view.checks.set(row.id, check);
          rows.append(line);
        }
      },
    };
    return view;
  }

  function displayName(kind, row) {
    if (kind === "anchor") return `Passage [${row.start}, ${row.end})`;
    if (row.label) return row.label;
    if (kind === "frame" && row.key) return `${row.key} · v${row.version}`;
    return `Document ${row.id.slice(0, 12)}`;
  }

  function validAnchor(row) {
    return HASH.test(row.id) && HASH.test(row.document_id)
      && Number.isInteger(row.start) && Number.isInteger(row.end)
      && row.start >= 0 && row.end > row.start;
  }

  function mount(host, {loadChoices, createInquiry, onCreated, openInquiry}) {
    const prefix = `folio-inquiry-author-${++instance}`;
    const form = node("form", undefined, "inquiry-author");
    const intro = node("p",
      "Define an inquiry and select the exact retained records it uses. Publication creates version 1 under its key.",
      "muted inquiry-author-intro");
    const basics = formGroup("Inquiry description", "All description fields are required.");
    const textGrid = node("div", undefined, "inquiry-author-fields");
    const description = [
      input("name", "Title", {maximum: 512}), input("key", "Stable key", {maximum: 256}),
      input("question", "Question", {rows: 2}), input("definition", "Definition", {rows: 2}),
      input("rationale", "Selection rationale", {rows: 2}),
    ];
    description[4].wrapper.classList.add("inquiry-author-wide");
    textGrid.append(...description.map(({wrapper}) => wrapper));
    basics.append(textGrid);

    const scope = formGroup("Scope", "Describe the boundaries in which this inquiry applies.");
    const scopeGrid = node("div", undefined, "inquiry-author-fields");
    const scopeInputs = SCOPE_FIELDS.map(([name, label]) => input(name, label, {maximum: 512}));
    const boundaries = input("boundaries", "Additional boundaries, one per line", {
      rows: 2, maximum: 2048, required: false,
    });
    boundaries.wrapper.classList.add("inquiry-author-wide");
    scopeGrid.append(...scopeInputs.map(({wrapper}) => wrapper), boundaries.wrapper);
    scope.append(scopeGrid);

    const membership = formGroup("Exact record selection",
      "Select at least one document and frame. Passages are optional and must belong to selected documents.");
    const tools = node("div", undefined, "inquiry-author-choice-tools");
    const total = node("p", undefined, "muted");
    total.setAttribute("role", "status");
    const refreshButton = button("Refresh choices", () => void refresh());
    tools.append(total, refreshButton);
    const snapshot = node("p", undefined, "muted inquiry-author-snapshot");
    snapshot.setAttribute("role", "status");
    snapshot.hidden = true;
    const panes = node("div", undefined, "inquiry-author-pickers");
    const selections = {document: new Map(), anchor: new Map(), frame: new Map()};
    const views = Object.fromEntries(Object.keys(TYPES).map((kind) => [
      kind, picker(kind, prefix, choose, pageTurn),
    ]));
    panes.append(views.document.panel, views.anchor.panel, views.frame.panel);
    membership.append(tools, snapshot, panes);

    const footer = node("div", undefined, "inquiry-author-submit");
    const submit = node("button", "Create inquiry", "inquiry-author-primary");
    submit.type = "submit";
    const another = button("Start another inquiry", reset);
    another.hidden = true;
    const message = node("p", undefined, "notice");
    message.setAttribute("role", "status");
    message.tabIndex = -1;
    message.hidden = true;
    footer.append(submit, another, message);
    form.append(intro, basics, scope, membership, footer);
    host.append(form);

    let activeDocument = "";
    let workspaceDigest = null;
    let submitting = false;
    let published = false;
    let disposed = false;

    function announce(text, focus = false) {
      message.textContent = text;
      message.hidden = !text;
      if (focus) message.focus();
    }

    function selectedGridSize() {
      const frames = [...selections.frame.values()];
      if (frames.some((frame) => !Number.isInteger(frame.position_count))) return null;
      return selections.anchor.size * frames.reduce((sum, frame) => sum + frame.position_count, 0);
    }

    function updateSelection() {
      for (const [kind, selected] of Object.entries(selections)) {
        const view = views[kind];
        view.selectedTitle.textContent = `${number(selected.size)} selected ${TYPES[kind].noun}`;
        view.selection.replaceChildren();
        for (const [id, row] of selected) {
          const item = node("li");
          const identity = node("div");
          identity.append(node("strong", displayName(kind, row)), node("code", id));
          if (kind === "anchor" && typeof row.exact === "string") {
            const characters = Array.from(row.exact);
            const preview = characters.slice(0, 160).join("");
            identity.append(node("span", preview, "inquiry-author-excerpt"));
            if (characters.length > 160 || row.preview_truncated) {
              identity.append(node("span", "Preview clipped", "muted"));
            }
          }
          const remove = button("Remove", () => {
            if (!choose(kind, row, false)) view.selectedTitle.focus();
          });
          remove.setAttribute("aria-label", `Remove ${displayName(kind, row)} ${id}`);
          item.append(identity, remove);
          view.selection.append(item);
        }
        for (const [id, check] of view.checks) check.checked = selected.has(id);
      }
      const size = selectedGridSize();
      total.textContent = size === null ? "Assessment cell count is unavailable for this selection."
        : `${number(size)} selected anchor–position cells · limit ${number(MAX_CELLS)}`;
    }

    function resetAnchorPage() {
      const view = views.anchor;
      view.pending += 1;
      view.page = null;
      view.offsets = [];
      view.loading = false;
      view.renderPage([], selections.anchor);
      view.rows.removeAttribute("aria-busy");
      view.previous.disabled = view.next.disabled = true;
      view.status.textContent = "Choose a document to see its retained passages.";
    }

    function syncDocuments(preferred) {
      const select = views.anchor.source;
      select.replaceChildren();
      for (const [id, row] of selections.document) {
        const title = displayName("document", row);
        const short = id.slice(0, 12);
        const option = node("option", title.includes(short) ? title : `${title} · ${short}`);
        option.value = id;
        select.append(option);
      }
      const next = [preferred, activeDocument].find((id) => selections.document.has(id))
        ?? selections.document.keys().next().value ?? "";
      select.disabled = !next;
      select.value = next;
      if (next === activeDocument) return;
      activeDocument = next;
      resetAnchorPage();
      if (activeDocument) void loadPage("anchor", 0, []);
    }

    function choose(kind, row, checked) {
      const selected = selections[kind];
      if (submitting || published) return selected.has(row.id);
      if (checked === selected.has(row.id)) return checked;
      if (checked && selected.size >= TYPES[kind].limit) {
        announce(`Select at most ${number(TYPES[kind].limit)} ${TYPES[kind].noun}.`);
        return false;
      }
      if (checked && kind === "anchor" && !selections.document.has(row.document_id)) {
        announce("Select the passage’s document first.");
        return false;
      }
      if (!checked && kind === "document"
          && [...selections.anchor.values()].some((item) => item.document_id === row.id)) {
        announce("Remove this document’s selected passages before removing the document.");
        return true;
      }
      if (checked) {
        selected.set(row.id, row);
        views[kind].selected.open = true;
      } else selected.delete(row.id);
      announce("");
      if (kind === "document") syncDocuments();
      updateSelection();
      return checked;
    }

    async function loadPage(kind, offset, offsets, focus = false) {
      if (disposed || (kind === "anchor" && !activeDocument)) return;
      const view = views[kind];
      const documentId = kind === "anchor" ? activeDocument : undefined;
      const sequence = ++view.pending;
      view.loading = true;
      view.rows.setAttribute("aria-busy", "true");
      view.previous.disabled = view.next.disabled = true;
      view.status.textContent = `Loading retained ${TYPES[kind].noun}…`;
      try {
        const page = await loadChoices(kind, {offset, documentId});
        if (disposed || sequence !== view.pending) return;
        if (workspaceDigest && page.workspace_sha256 !== workspaceDigest) {
          snapshot.textContent = "Workspace records changed. Selected IDs will be checked at publication.";
          snapshot.hidden = false;
        }
        workspaceDigest = page.workspace_sha256;
        const entries = page.entries.filter((row) => HASH.test(row.id)
          && (kind !== "anchor" || (validAnchor(row) && row.document_id === documentId)));
        view.page = page;
        view.offsets = offsets;
        view.renderPage(entries, selections[kind]);
        view.status.textContent = entries.length
          ? `${number(page.offset + 1)}–${number(page.offset + entries.length)} of ${number(page.total)}`
          : page.total
            ? "This page no longer has choices. Refresh choices to reload the retained records."
            : `No retained ${TYPES[kind].noun} in this scope.`;
      } catch (error) {
        if (disposed || sequence !== view.pending) return;
        view.status.textContent = error?.message ?? "The retained choices could not be loaded.";
      } finally {
        if (!disposed && sequence === view.pending) {
          view.loading = false;
          view.rows.removeAttribute("aria-busy");
          view.previous.disabled = !view.offsets.length;
          view.next.disabled = !Number.isInteger(view.page?.next_offset);
          if (focus) view.status.focus();
        }
      }
    }

    function pageTurn(kind, direction) {
      const view = views[kind];
      if (view.loading || !view.page) return;
      if (direction === "next" && Number.isInteger(view.page.next_offset)) {
        void loadPage(kind, view.page.next_offset, [...view.offsets, view.page.offset], true);
      } else if (direction === "previous" && view.offsets.length) {
        void loadPage(kind, view.offsets.at(-1), view.offsets.slice(0, -1), true);
      }
    }

    function refresh() {
      return Promise.all(Object.keys(TYPES).map((kind) => loadPage(kind, 0, [])));
    }

    function includeAnchor(identity, anchor) {
      if (disposed || submitting || published) return false;
      const row = {...anchor, id: identity};
      if (!validAnchor(row)) {
        announce("Use a retained passage with an exact document ID and Unicode span.");
        return false;
      }
      const hasDocument = selections.document.has(row.document_id);
      if ((!hasDocument && selections.document.size >= TYPES.document.limit)
          || (!selections.anchor.has(identity) && selections.anchor.size >= TYPES.anchor.limit)) {
        announce("The document or passage selection is at its limit.");
        return false;
      }
      if (!hasDocument) {
        selections.document.set(row.document_id,
          views.document.choices.get(row.document_id) ?? {id: row.document_id});
      }
      selections.anchor.set(identity, row);
      views.document.selected.open = views.anchor.selected.open = true;
      syncDocuments(row.document_id);
      updateSelection();
      announce("The exact passage and its document are selected.");
      return true;
    }

    function includeFramework(entry) {
      if (disposed || submitting || published) return false;
      const frames = entry.frames.map((frame) => ({
        id: frame.frame_id, label: `${entry.name} · ${frame.axis}`, position_count: frame.position_count,
      }));
      if (!HASH.test(entry.document_id) || !frames.length || frames.some((frame) => !HASH.test(frame.id))) {
        announce("Use a retained P3IF source with at least one projected frame.");
        return false;
      }
      const newDocuments = Number(!selections.document.has(entry.document_id));
      const newFrames = new Set(frames.filter((frame) => !selections.frame.has(frame.id)).map((frame) => frame.id));
      if (selections.document.size + newDocuments > TYPES.document.limit
          || selections.frame.size + newFrames.size > TYPES.frame.limit) {
        announce("The document or frame selection is at its limit.");
        return false;
      }
      selections.document.set(entry.document_id, {id: entry.document_id, label: entry.name});
      for (const frame of frames) selections.frame.set(frame.id, frame);
      views.document.selected.open = views.frame.selected.open = true;
      syncDocuments(entry.document_id);
      updateSelection();
      announce("The P3IF source and projected frames are selected in this draft.");
      return true;
    }

    function includeChange(draft) {
      if (disposed || submitting) return false;
      const evidence = draft.evidence;
      const documents = new Map([evidence.before, evidence.after].map((side) => [
        side.document_id, {id: side.document_id, label: side.name},
      ]));
      const anchors = draft.anchors.map((anchor) => ({...anchor, id: anchor.anchor_id}));
      const frames = draft.frames.map((frame) => ({
        id: frame.frame_id, label: `${evidence.framework_id} · ${frame.axis}`, position_count: frame.position_count,
      }));
      if (!draft.document_ids.every((id) => HASH.test(id) && documents.has(id))
          || draft.document_ids.length !== documents.size || !anchors.length
          || anchors.some((row) => !validAnchor(row) || !documents.has(row.document_id))
          || frames.some((row) => !HASH.test(row.id) || !Number.isInteger(row.position_count) || row.position_count < 1)) {
        announce("The retained comparison returned an invalid source, passage, or frame selection.", true);
        return false;
      }
      const next = {
        document: new Map(published ? [] : selections.document),
        anchor: new Map(published ? [] : selections.anchor),
        frame: new Map(published ? [] : selections.frame),
      };
      for (const [id, row] of documents) next.document.set(id, row);
      for (const row of anchors) next.anchor.set(row.id, row);
      for (const row of frames) next.frame.set(row.id, row);
      if (Object.keys(TYPES).some((kind) => next[kind].size > TYPES[kind].limit)
          || next.anchor.size * [...next.frame.values()].reduce((sum, row) => sum + row.position_count, 0) > MAX_CELLS) {
        announce("Adding these exact sources, passages, and frames would exceed this inquiry draft’s limits.", true);
        return false;
      }

      const label = `${evidence.kind} ${evidence.event_id}`;
      const binding = `P3IF ${evidence.change} ${evidence.kind} ${JSON.stringify(evidence.event_id)} · before import ${evidence.before.import_id} · after import ${evidence.after.import_id}.`;
      const rationale = description.find(({control}) => control.name === "rationale").control;
      const existing = published ? "" : rationale.value;
      const current = existing || "Both snapshot sources establish the comparison scope. Retained anchors quote the declaration where it is present.";
      const bound = current.split(/\r?\n/).includes(binding) ? current : `${current}${current.endsWith("\n") ? "" : "\n"}${binding}`;
      if (bound.length > rationale.maxLength) {
        announce("The selection rationale has too little room for the exact comparison identities. Edit it before adding this change.", true);
        return false;
      }

      reset();
      rationale.value = bound;
      rationale.setCustomValidity("");
      for (const [kind, rows] of Object.entries(next)) {
        for (const [id, row] of rows) selections[kind].set(id, row);
        views[kind].selected.open = rows.size > 0;
      }
      const defaults = {
        name: `P3IF ${evidence.change} · ${label}`,
        question: `What changed for ${label} across these P3IF snapshots, and what does that change mean in this inquiry?`,
        definition: "Compare the selected declaration across two verified P3IF snapshots using their retained sources and stable IDs.",
        domain: evidence.framework_id,
        scale: `One declared ${evidence.kind} across two P3IF snapshots`,
        time: "The selected before and after snapshot order",
        population: `Retained declarations for ${evidence.framework_id}`,
        purpose: "Assess a declared P3IF snapshot change",
      };
      for (const {control} of [...description, ...scopeInputs]) {
        if (!control.value.trim() && Object.hasOwn(defaults, control.name)) {
          control.value = defaults[control.name].slice(0, control.maxLength);
          control.setCustomValidity("");
        }
      }
      syncDocuments(anchors[0].document_id);
      updateSelection();
      announce(frames.length
        ? "The exact comparison evidence and projected frames are selected. Review the draft and choose a stable key before publishing."
        : "The exact comparison evidence is selected. Choose a retained frame and a stable key before publishing.");
      return true;
    }

    function reset() {
      if (disposed || !published) return false;
      form.reset();
      for (const {control} of [...description, ...scopeInputs]) control.setCustomValidity("");
      for (const [kind, selected] of Object.entries(selections)) {
        selected.clear();
        views[kind].selected.open = false;
      }
      syncDocuments();
      updateSelection();
      announce("");
      published = false;
      submit.disabled = false;
      another.hidden = true;
      description[0].control.focus();
      return true;
    }

    views.anchor.source.addEventListener("change", () => {
      const chosen = views.anchor.source.value;
      if (chosen !== activeDocument && selections.document.has(chosen)) {
        activeDocument = chosen;
        resetAnchorPage();
        void loadPage("anchor", 0, []);
      }
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (disposed || submitting || published) return;
      const fields = [...description, ...scopeInputs];
      const blank = fields.find(({control}) => !control.value.trim());
      if (blank) {
        blank.control.setCustomValidity("Enter a nonempty value.");
        blank.control.reportValidity();
        return;
      }
      if (!selections.document.size || !selections.frame.size) {
        announce("Select at least one retained document and frame.", true);
        return;
      }
      const cellCount = selectedGridSize();
      if (cellCount !== null && cellCount > MAX_CELLS) {
        announce(`This selection exceeds the ${number(MAX_CELLS)}-cell limit. Reduce its passages or frames.`, true);
        return;
      }
      const authored = (inputs) => Object.fromEntries(inputs.map(({control}) => [control.name, control.value]));
      const spec = {
        ...authored(description), version: 1, revision_of: null,
        scope: {
          ...authored(scopeInputs), boundaries: boundaries.control.value.split(/\r?\n/).filter((line) => line.trim()),
        },
        document_ids: [...selections.document.keys()],
        anchor_ids: [...selections.anchor.keys()],
        frame_ids: [...selections.frame.keys()],
      };
      submitting = true;
      submit.disabled = true;
      announce("Validating and publishing the inquiry…");
      let receipt;
      try {
        receipt = await createInquiry(spec);
      } catch (error) {
        if (!disposed) announce(error?.message ?? "The inquiry could not be created.", true);
        return;
      } finally {
        submitting = false;
        if (!disposed) submit.disabled = false;
      }
      if (disposed) return;
      published = true;
      submit.disabled = true;
      another.hidden = false;
      const saved = node("span", "Inquiry published ");
      saved.append(node("code", receipt.inquiry_id));
      message.replaceChildren(saved);
      if (openInquiry) {
        const reopen = node("button", "Open inquiry");
        reopen.type = "button";
        reopen.addEventListener("click", () => void openInquiry(receipt.inquiry_id));
        message.append(node("span", " · Next: open it, choose Author and review assessments, assess, then review. "), reopen);
      }
      message.hidden = false;
      message.focus();
      try {
        await onCreated(receipt);
      } catch {
        if (!disposed) message.append(node("span", " · Open the inquiry from the catalog."));
      }
    });

    updateSelection();
    resetAnchorPage();
    syncDocuments();
    void refresh();
    return {refresh, includeAnchor, includeFramework, includeChange, reset, destroy() { disposed = true; form.remove(); }};
  }

  window.FolioInquiryAuthoring = {mount};
})();
