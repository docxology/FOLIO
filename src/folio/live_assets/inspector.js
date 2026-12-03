"use strict";

const FolioInspect = (() => {
  const text = (tag, value, className) => {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    if (className) node.className = className;
    return node;
  };
  const number = new Intl.NumberFormat().format;
  const short = (id) => id.slice(0, 12);
  const words = (value) => String(value).replaceAll("_", " ");
  const span = (start, end) => `[${number(start)}, ${number(end)})`;
  const button = (label, action) => {
    const node = text("button", label);
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  };
  const record = (id, params = {}) => ({kind: "record", id, params});
  const HASH = /^[a-f0-9]{64}$/;
  const ROLES = Object.freeze({
    before: "Before (baseline)", after: "After (comparison)", both: "Before & After (shared source)",
  });
  const facts = (entries) => {
    const list = text("dl", undefined, "facts");
    for (const [label, value] of entries) {
      const detail = text("dd");
      detail.append(value instanceof Node ? value : String(value));
      list.append(text("dt", label), detail);
    }
    return list;
  };
  const section = (title) => {
    const host = text("section", undefined, "detail-section");
    host.append(text("h3", title));
    return host;
  };

  function exactExcerpt(data, current, open, linkDocument = true) {
    const host = section("Exact source");
    const item = data.excerpt;
    const statuses = {
      unavailable: "A required retained object or parser is unavailable.",
      integrity_failure: "The source or quotation failed exact verification.",
      budget: "Source verification reached its bounded replay budget.",
    };
    if (!item) {
      host.append(text("p", statuses[data.source_status] ?? "No source excerpt is available.", "notice"));
      return host;
    }
    const page = (start, end) => open({
      ...record(data.record_id, {...current.params, start, end}), expected: data.workspace_sha256,
    });
    const links = text("div", undefined, "pager");
    if (item.previous_start !== null) {
      links.append(button("Previous source excerpt", () => page(item.previous_start, item.start)));
    }
    if (item.next_start !== null) {
      links.append(button("Next source excerpt", () =>
        page(item.next_start, Math.min(item.next_start + 4096, item.scope_end))));
    }
    host.append(
      text("p", `Verified replay · Unicode codepoints ${span(item.start, item.end)} of ${span(item.scope_start, item.scope_end)}`, "muted"),
      text("blockquote", item.exact || "The verified source is empty."),
      links,
      facts([
        ["Document", item.anchor_id && linkDocument ? button(short(item.document_id), () => open(record(item.document_id))) : text("code", item.document_id)],
        ["Source SHA-256", text("code", item.source_sha256)],
        ["Text SHA-256", text("code", item.text_sha256)],
        ["Parser", `${item.parser.name} ${item.parser.version} · ${item.parser.encoding}`],
        ["Extraction", `Normalization ${item.parser.normalization} · newlines ${item.parser.newline_policy}`],
        ["Locators", item.locators.length ? item.locators.join(" · ") : "None for this span"],
        ["Unavailable regions", number(item.unavailable_regions)],
      ]),
    );
    for (const limitation of item.limitations) host.append(text("p", limitation, "muted"));
    return host;
  }

  function provenance(body, data, current, open) {
    body.append(facts([
      ["Record SHA-256", text("code", data.record_id)],
      ["Record kind", words(data.record_kind)],
      ["Canonical JSON", `${number(data.canonical_size)} bytes`],
    ]));
    if (data.source_status !== "not_applicable") body.append(exactExcerpt(data, current, open));
    const links = section("Exact record links");
    links.append(text("p", data.total_links
      ? `${number(data.link_offset + 1)}–${number(data.link_offset + data.links.length)} of ${number(data.total_links)} declared links`
      : "No direct links were declared.", "muted"));
    const list = text("ul");
    for (const item of data.links) {
      const row = text("li");
      const link = item.relation;
      row.append(text("span", `${words(item.direction)} · ${link.field} · ${words(link.role)} · `));
      if (item.related_id && item.retained) {
        row.append(button(`${words(item.related_kind)} ${short(item.related_id)}`, () => open(record(item.related_id))));
      } else {
        row.append(text("code", item.related_id ?? link.target_id),
          text("span", item.retained === false ? " · missing record" : ` · ${words(link.target_kind)} reference`));
      }
      list.append(row);
    }
    if (data.links.length) links.append(list);
    if (data.next_link_offset !== null) {
      links.append(button("Next record links", () => open({
        ...record(data.record_id, {...current.params, link_offset: data.next_link_offset}),
        expected: data.workspace_sha256,
      })));
    }
    body.append(links);
    const canonical = section("Canonical record");
    if (typeof data.canonical_json === "string") {
      const disclosure = text("details");
      disclosure.append(text("summary", "View exact canonical JSON"), text("pre", data.canonical_json));
      canonical.append(disclosure);
    } else {
      canonical.append(text("p", "The retained record exceeds the inline JSON display limit.", "muted"));
    }
    body.append(canonical);
  }

  function select(label, choices) {
    const node = text("select");
    node.setAttribute("aria-label", label);
    for (const [value, title] of choices) {
      const option = text("option", title);
      option.value = value;
      node.append(option);
    }
    return node;
  }

  function inquiryPassageRevision(host, model, inquiryId, {api, post, signal, onSaved}) {
    const form = text("form", undefined, "inquiry-author");
    const field = text("label", "Passage SHA-256", "inquiry-author-field");
    const identity = text("input");
    identity.type = "text";
    identity.required = true;
    identity.maxLength = 64;
    identity.pattern = "[0-9a-f]{64}";
    identity.autocapitalize = "off";
    identity.spellcheck = false;
    field.append(identity);
    const includeLabel = text("label", "Also select this passage’s source document");
    const include = text("input");
    include.type = "checkbox";
    includeLabel.prepend(include);
    includeLabel.hidden = true;
    const submit = text("button", "Save new inquiry version", "inquiry-author-primary");
    submit.type = "submit";
    submit.disabled = true;
    const status = text("p", undefined, "muted");
    status.setAttribute("role", "status");
    const proof = text("div");
    let verified;
    let writing = false;
    let reading = false;

    function canSave() {
      submit.disabled = !verified || reading || writing || (verified.outside && !include.checked);
    }

    function reset() {
      verified = undefined;
      include.checked = false;
      includeLabel.hidden = true;
      proof.replaceChildren();
      status.textContent = "";
      canSave();
    }

    async function preview(params = {}, expected) {
      const id = identity.value.trim();
      if (reading || writing || !identity.reportValidity()) return;
      if (model.anchor_ids.includes(id)) {
        status.textContent = "This passage is already selected in the inquiry.";
        return;
      }
      reading = true;
      canSave();
      status.textContent = "Replaying the exact passage…";
      try {
        const result = await api(`/api/provenance/${id}`, params, signal);
        if (signal.aborted || id !== identity.value.trim()) return;
        const item = result.excerpt;
        if (result.source_status !== "verified" || item?.anchor_id !== id ||
            (expected && result.workspace_sha256 !== expected)) {
          throw new Error("The passage could not be verified at this workspace revision.");
        }
        const outside = !model.document_ids.includes(item.document_id);
        verified = {id, outside};
        includeLabel.hidden = !outside;
        status.textContent = outside
          ? "Passage verified. Explicitly select its source document to continue."
          : "Passage verified against the retained source.";
        proof.replaceChildren(exactExcerpt(result, {params}, (page) => {
          if (page.id === id) void preview(page.params, page.expected);
        }, false));
      } catch (error) {
        if (!signal.aborted && id === identity.value.trim()) {
          reset();
          status.textContent = error.message;
        }
      } finally {
        reading = false;
        canSave();
      }
    }

    identity.addEventListener("input", reset);
    include.addEventListener("change", canSave);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (submit.disabled || !verified) return;
      writing = true;
      identity.disabled = include.disabled = true;
      canSave();
      status.textContent = "Verifying and retaining the inquiry revision…";
      try {
        const receipt = await post("/api/authoring/inquiry-passage-revisions", {
          inquiry_id: inquiryId, anchor_id: verified.id, include_document: include.checked,
        });
        if (!signal.aborted) await onSaved(receipt.inquiry_id);
      } catch (error) {
        if (!signal.aborted) status.textContent = error.message;
      } finally {
        writing = false;
        identity.disabled = include.disabled = false;
        canSave();
      }
    });
    const tools = text("div", undefined, "pager");
    tools.append(button("Verify passage", () => { void preview(); }), submit);
    form.append(text("p", "Add an exact passage by saving a new inquiry version. The previous version keeps its original selection.", "muted"),
      field, tools, status, proof, includeLabel);
    host.append(form);
    identity.focus();
  }

  function inquiry(body, data, current, open) {
    const model = data.inquiry;
    let analytics = data.analytics;
    body.append(text("p", model.question), facts([
      ["Inquiry SHA-256", text("code", current.id)],
      ["Version", `${model.key} · v${model.version}`],
      ["Inquiry lineage", data.revision_status === "stale" ? "Historical" : words(data.revision_status)],
      ["Declared sources", number(analytics.documents.length)],
      ["Selected passages", number(analytics.passages.length)],
      ["Assessment cells", number(analytics.cells.length)],
    ]), button("Inspect inquiry provenance", () => open(record(current.id))),
    button("Audit P3IF evidence", () => open({kind: "p3if-audit", id: current.id, params: {}})));
    if (model.revision_of) body.append(button("Inspect predecessor", () => open({kind: "inquiry", id: model.revision_of, params: {}})));
    for (const issue of data.issues) body.append(text("p", issue, "notice"));

    const scope = section("Assessment cells and citations");
    const filters = text("div", undefined, "pager");
    const frame = select("Inquiry frame", [["", "All frames"], ...analytics.frames.map(item => [item.id, item.label])]);
    const source = select("Inquiry source", [["", "All sources"], ...analytics.documents.map(item => [item.id, item.label])]);
    filters.append(frame, source);
    scope.append(filters);
    const summary = text("p", undefined, "muted");
    summary.setAttribute("role", "status");
    const rows = text("div");
    scope.append(summary, rows);
    const draw = () => {
      const cells = analytics.cells.filter(item =>
        (!frame.value || frame.value === item.frame_id) && (!source.value || source.value === item.document_id));
      const states = new Map();
      for (const item of cells) states.set(item.status, (states.get(item.status) ?? 0) + 1);
      const passages = analytics.passages.filter(item => !source.value || source.value === item.document_id);
      const verified = passages.filter(item => item.citation_eligibility === "verified").length;
      summary.textContent = `${number(cells.length)} cells · ${number(verified)} of ${number(passages.length)} selected passages verified`;
      rows.replaceChildren();
      if (states.size) rows.append(facts([...states].sort().map(([state, count]) => [words(state), number(count)])));
      const projected = cells.filter(item => item.projection === "projected").length;
      const unknown = cells.filter(item => item.projection === "origin_unknown").length;
      const outside = cells.filter(item => item.outside_witness_ids?.length).length;
      const scoped = (count, one, many) => `${number(count)} ${count === 1 ? one : many}`;
      const witnesses = cells.filter(item => item.witness_for?.length).length;
      const viaWitness = cells.filter(item => item.passage_status === "via_witness").length;
      if (viaWitness) rows.append(text("p", `${scoped(viaWitness, "cell is", "cells are")} observed only through another passage and read "via witness" per passage.`, "muted"));
      if (witnesses) rows.append(text("p", `${scoped(witnesses, "cell marks", "cells mark")} a passage cited as the witness for another passage's judgment.`, "muted"));
      if (projected) rows.append(text("p", `${scoped(projected, "cell shows", "cells show")} a judgment authored in another inquiry, projected here by target and frame.`, "muted"));
      if (unknown) rows.append(text("p", `${scoped(unknown, "cell shows", "cells show")} a judgment whose authoring inquiry is not recorded.`, "muted"));
      if (outside) rows.append(text("p", `${scoped(outside, "cell rests", "cells rest")} on a witness passage outside this inquiry's selection.`, "muted"));
      const passageList = text("div");
      passageList.tabIndex = -1;
      passageList.setAttribute("aria-label", "Selected passages");
      let offset = 0;
      const drawPassages = () => {
        passageList.replaceChildren();
        const end = Math.min(offset + 8, passages.length);
        for (const passage of passages.slice(offset, end)) {
          const line = text("div", undefined, "result-header");
          line.append(button(`Inspect passage ${short(passage.id)}`, () => open(record(passage.id))),
            text("span", words(passage.citation_eligibility), "muted"));
          passageList.append(line);
        }
        const nav = text("div", undefined, "pager");
        if (offset) nav.append(button("Previous passages", () => { offset -= 8; drawPassages(); passageList.focus(); }));
        if (end < passages.length) nav.append(button("Next passages", () => { offset += 8; drawPassages(); passageList.focus(); }));
        passageList.append(nav);
      };
      drawPassages();
      rows.append(passageList);
    };
    frame.addEventListener("change", draw);
    source.addEventListener("change", draw);
    draw();
    body.append(scope);
    return (next) => {
      analytics = next.analytics;
      draw();
    };
  }

  function auditSide(label, selection, source, open) {
    const side = text("div", undefined, "detail-section");
    side.append(text("h5", label));
    if (!selection || !source) {
      side.append(text("p", "No replayed source is available for this side.", "muted"));
      return side;
    }
    side.append(facts([
      ["Anchor check", words(selection.status)],
      ["Document selected", selection.document_selected ? "Yes" : "No"],
      ["Import", button(short(source.import_id), () => open(record(source.import_id)))],
      ["Source SHA-256", text("code", source.source_sha256)],
      ["Text SHA-256", text("code", source.text_sha256)],
      ["Parser", `${source.parser.name} ${source.parser.version} · ${source.parser.encoding}`],
    ]));
    if (source.span) side.append(facts([
      ["JSON Pointer", text("code", source.span.pointer)],
      ["Unicode codepoints", span(source.span.start, source.span.end)],
    ]));
    else side.append(text("p", "The declaration is absent on this replayed side.", "muted"));
    if (selection.anchor_id) side.append(button(
      `Inspect exact ${label} anchor ${short(selection.anchor_id)}`,
      () => open(record(selection.anchor_id)),
    ));
    return side;
  }

  function auditInquiry(body, data, open) {
    body.append(facts([
      ["Inquiry SHA-256", text("code", data.inquiry_id)],
      ["Comparison evidence", words(data.status)],
      ["Attributed review", words(data.review_status)],
    ]), text("p", "The audit checks source replay and selected records. Attributed review describes the retained decision.", "muted"));
    for (const issue of data.issues) body.append(text("p", issue, "notice"));
    if (!data.bindings.length && data.status === "unbound") {
      body.append(text("p", "No saved P3IF comparison reference was found in this inquiry.", "muted"));
    }
    for (const binding of data.bindings) {
      const host = section(`${words(binding.change)} ${words(binding.kind)}`);
      host.append(facts([
        ["Stable event ID", text("code", binding.event_id)],
        ["Evidence status", words(binding.status)],
        ["Before import SHA-256", text("code", binding.before_import_id)],
        ["After import SHA-256", text("code", binding.after_import_id)],
      ]));
      if (binding.evidence?.fields.length) host.append(facts([
        ["Changed fields", binding.evidence.fields.join(", ")],
      ]));
      for (const issue of binding.issues) host.append(text("p", issue, "notice"));
      host.append(auditSide(ROLES.before, binding.before, binding.evidence?.before, open),
        auditSide(ROLES.after, binding.after, binding.evidence?.after, open));
      body.append(host);
    }
    const assessments = section("Retained assessment evidence");
    if (!data.assessments.length && !data.unresolved_assessments.length) {
      assessments.append(text("p", "No current comparison assessment was identified.", "muted"));
    }
    for (const item of data.unresolved_assessments) assessments.append(facts([
      ["Unresolved assessment", button(short(item.assessment_id), () => open(record(item.assessment_id)))],
      ["Reason", words(item.reason)],
    ]));
    for (const assessment of data.assessments) {
      const card = text("article", undefined, "detail-section");
      card.append(facts([
        ["Assessment", button(short(assessment.assessment_id), () => open(record(assessment.assessment_id)))],
        ["Run", button(short(assessment.run_id), () => open(record(assessment.run_id)))],
        ["Attributed review", words(assessment.review_status)],
        ["Citation integrity", words(assessment.citation_integrity)],
      ]));
      for (const evidence of assessment.evidence) card.append(facts([
        ["Citation relation", words(evidence.relation)],
        ["Citation integrity", words(evidence.citation_integrity)],
        ["Evidence", button(short(evidence.evidence_id), () => open(record(evidence.evidence_id)))],
      ]));
      assessments.append(card);
    }
    body.append(assessments);
  }

  function validComparison(value) {
    const side = (item) => item && typeof item === "object" && HASH.test(item.import_id ?? "")
      && HASH.test(item.document_id ?? "") && (item.anchor_id === null || HASH.test(item.anchor_id ?? ""));
    return Boolean(value && typeof value === "object" && typeof value.event_id === "string"
      && typeof value.kind === "string" && typeof value.change === "string" && side(value.before) && side(value.after));
  }

  function roleOf(comparison, id) {
    const inBefore = [comparison.before.import_id, comparison.before.document_id, comparison.before.anchor_id].includes(id);
    const inAfter = [comparison.after.import_id, comparison.after.document_id, comparison.after.anchor_id].includes(id);
    return inBefore && inAfter ? "both" : inBefore ? "before" : inAfter ? "after" : null;
  }

  function comparisonRoles(host, comparison, current, open) {
    const active = current.role ?? roleOf(comparison, current.id);
    const heading = text("h3", "Comparison snapshot roles");
    heading.id = "detail-roles-title";
    const summary = text("p", `${comparison.change} ${comparison.kind} · ${comparison.event_id}${comparison.rewired ? " · rewired" : ""}`, "muted");
    const status = text("p", active
      ? `Currently viewing: ${ROLES[active]}. Both snapshot roles stay listed while you drill down or go Back.`
      : "Currently viewing a linked record outside either snapshot. Both snapshot roles stay listed here.", "muted");
    const cards = text("div", undefined, "detail-role-cards");
    for (const key of ["before", "after"]) {
      const side = comparison[key];
      const card = text("article", undefined, `detail-role detail-role-${key}`);
      const isActive = active === key || active === "both";
      if (isActive) card.setAttribute("aria-current", "true");
      card.append(text("h4", `${ROLES[key]}${isActive ? " · Currently viewing" : ""}`),
        text("p", side.name ?? "Unnamed snapshot"));
      card.append(text("p", side.pointer === null
        ? "Verified absence: this snapshot declares no entry with this kind and stable ID."
        : `JSON Pointer ${side.pointer} · Unicode codepoints ${span(side.start, side.end)}`, side.pointer === null ? "notice" : "muted"));
      const switches = text("div", undefined, "pager");
      const go = (label, id) => {
        const control = button(label, () => open({...record(id), role: roleOf(comparison, id) ?? key}));
        control.setAttribute("aria-label", `${label} · ${ROLES[key]}`);
        if (current.id === id) control.setAttribute("aria-current", "page");
        switches.append(control);
      };
      go("Import", side.import_id);
      go("Source document", side.document_id);
      if (side.anchor_id) go("Retained anchor", side.anchor_id);
      card.append(switches);
      cards.append(card);
    }
    if (comparison.before.document_id === comparison.after.document_id) {
      cards.append(text("p", `${ROLES.both}: both snapshots replay the same retained source bytes.`, "muted"));
    }
    host.replaceChildren(heading, summary, status, cards);
    host.hidden = false;
  }

  function create(api, authoring) {
    const dialog = document.getElementById("detail");
    const title = document.getElementById("detail-title");
    const body = document.getElementById("detail-body");
    const back = document.getElementById("detail-back");
    const close = document.getElementById("detail-close");
    const roles = document.getElementById("detail-roles");
    let comparison = null;
    let history = [];
    let request;
    let opener;
    async function render() {
      request?.abort();
      const controller = new AbortController();
      request = controller;
      const current = history.at(-1);
      back.hidden = history.length < 2;
      if (comparison && roles) comparisonRoles(roles, comparison, current, push);
      else if (roles) {
        roles.hidden = true;
        roles.replaceChildren();
      }
      title.textContent = {
        inquiry: "Inspect inquiry", "p3if-audit": "Comparative evidence audit", record: "Inspect record",
      }[current.kind];
      body.replaceChildren(text("p", "Reading retained workspace data…", "muted"));
      try {
        const route = {
          inquiry: "inquiries", "p3if-audit": "p3if-inquiry-audit", record: "provenance",
        }[current.kind];
        const data = await api(`/api/${route}/${current.id}`, current.params, controller.signal);
        if (controller.signal.aborted) return;
        body.replaceChildren();
        if (current.expected && current.expected !== data.workspace_sha256) {
          body.append(text("p", "The workspace changed since the previous provenance page.", "notice"),
            button("Reload record links", () => {
              history[history.length - 1] = record(current.id, {...current.params, link_offset: 0});
              void render();
            }));
          title.focus();
          return;
        }
        if (current.kind === "inquiry") {
          title.textContent = data.inquiry.name;
          const update = inquiry(body, data, current, push);
          if (authoring.writable()) {
            if (data.revision_status === "current") {
              const selection = section("Inquiry evidence selection");
              const add = button("Add exact passage to inquiry", () => {
                add.remove();
                inquiryPassageRevision(selection, data.inquiry, current.id, {
                  api, post: authoring.post, signal: controller.signal,
                  onSaved: async (id) => {
                    history.push({kind: "inquiry", id, params: {}});
                    await render();
                    await authoring.onChanged();
                  },
                });
              });
              selection.append(add);
              body.append(selection);
            }
            const assessment = section("Evidence-backed assessment");
            const open = button("Author and review assessments", () => {
              open.remove();
              window.FolioAssessmentAuthoring.mount(assessment, {
                inquiryId: current.id,
                api: authoring.read,
                post: authoring.post,
                provenance: (id, signal, params = {}) => api(`/api/provenance/${id}`, params, signal),
                inspectRecord: (id) => push(record(id)),
                onChanged: async () => {
                  if (!controller.signal.aborted) {
                    try {
                      const next = await api(`/api/inquiries/${current.id}`, {}, controller.signal);
                      if (!controller.signal.aborted) update(next);
                    } catch (error) {
                      if (!controller.signal.aborted) {
                        assessment.append(text("p", `The inquiry summary could not refresh. ${error.message}`, "notice"));
                      }
                    }
                  }
                  await authoring.onChanged();
                },
              });
            });
            assessment.append(open);
            body.append(assessment);
          }
        } else if (current.kind === "p3if-audit") {
          auditInquiry(body, data, push);
        } else {
          title.textContent = `Provenance · ${words(data.record_kind)}`;
          provenance(body, data, current, push);
        }
        title.focus({preventScroll: true});
      } catch (error) {
        if (controller.signal.aborted) return;
        body.replaceChildren(text("p", error.message, "notice"));
        if (error.retryable) {
          const retry = button("Retry inspection", () => { void render(); });
          body.append(retry);
          retry.focus();
        } else {
          title.focus({preventScroll: true});
        }
      }
    }
    const push = (current) => { history.push(current); void render(); };
    back.addEventListener("click", () => { history.pop(); void render(); });
    close.addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => {
      request?.abort();
      if (opener?.isConnected) opener.focus();
    });
    return (id, kind = "record", params = {}, options = {}) => {
      if (!HASH.test(id)) return;
      comparison = validComparison(options.comparison) ? options.comparison : null;
      const role = comparison ? roleOf(comparison, id) ?? comparison.active_role ?? null : null;
      history = [{id, kind, params, role}];
      // A switch made inside the open dialog keeps the control that first opened it,
      // so closing always returns focus to the page rather than to a replaced node.
      if (!dialog.open) {
        opener = document.activeElement;
        dialog.showModal();
      }
      return render();
    };
  }
  return {create};
})();
