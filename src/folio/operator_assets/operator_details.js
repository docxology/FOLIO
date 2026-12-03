"use strict";

function createInspector(snapshot, labels) {
  const dialog = document.getElementById("inspector");
  const title = document.getElementById("inspector-title");
  const body = document.getElementById("inspector-body");
  const anchors = new Map(snapshot.anchors.map((item) => [item.anchor_id, item]));
  const sources = new Map(snapshot.documents.map((item) => [item.document_id, item]));
  const documents = new Map(snapshot.analytics.documents.map((item) => [item.id, item]));
  const frames = new Map(snapshot.analytics.frames.map((item) => [item.id, item]));
  const positions = new Map(snapshot.analytics.frames.map((frame) => [
    frame.id, new Map(frame.positions.map((position) => [position.key, position.label])),
  ]));
  const references = new Map(snapshot.references.map((item) => [item.id, item]));
  const actions = new Map(snapshot.analytics.actions.map((item) => [item.id, item]));
  const stride = 1024;
  const checkpoints = new WeakMap();
  let opener = null;

  const element = (tag, text = "", className = "") => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const notice = (message) => element("p", message, "notice");
  const code = (value) => element("code", value ?? "Unavailable");
  const humanize = (value) => String(value ?? "Unavailable").replaceAll("_", " ");
  const label = (table, key) =>
    (table instanceof Map ? table.get(key) : table[key]) ?? humanize(key);
  const citation = (value) => ({
    verified: "Verified", unavailable: "Unavailable", mismatch: "Mismatch", unchecked: "Unchecked",
  }[value] ?? "Unchecked");
  const spanLabel = (start, end) => `[${start}, ${end})`;
  const metadata = (entries) => {
    const list = element("dl", "", "data-pair");
    for (const [key, value] of entries) {
      const detail = element("dd");
      detail.append(value instanceof Node ? value : String(value ?? "Unavailable"));
      list.append(element("dt", key), detail);
    }
    return list;
  };
  const reasons = (messages) => {
    const list = element("ul");
    for (const message of messages) list.append(element("li", message));
    return list;
  };
  const section = (heading) => {
    const result = element("section", "", "detail");
    result.append(element("h3", heading));
    return result;
  };
  const pager = (count, size, caption, render) => {
    const block = element("div");
    const results = element("div");
    results.tabIndex = -1;
    results.setAttribute("role", "group");
    results.setAttribute("aria-label", caption);
    block.append(results);
    const nav = element("div", "", "pages");
    const status = element("span");
    status.setAttribute("role", "status");
    const previous = element("button", "Previous");
    const next = element("button", "Next");
    previous.type = next.type = "button";
    previous.setAttribute("aria-label", `Previous ${caption}`);
    next.setAttribute("aria-label", `Next ${caption}`);
    nav.append(status, previous, next);
    if (count > size) block.append(nav);
    let offset = 0;
    const draw = () => {
      const end = Math.min(offset + size, count);
      results.replaceChildren();
      for (let index = offset; index < end; index += 1) results.append(render(index));
      status.textContent = `${offset + 1}–${end} of ${count}`;
      previous.disabled = offset === 0;
      next.disabled = end >= count;
    };
    const turn = (delta) => {
      offset += delta;
      draw();
      results.focus();
    };
    previous.addEventListener("click", () => turn(-size));
    next.addEventListener("click", () => turn(size));
    draw();
    return block;
  };
  const move = (text, offset, count) => {
    for (let index = 0; index < count; index += 1) {
      const point = text.codePointAt(offset);
      if (point === undefined) return null;
      offset += point > 0xffff ? 2 : 1;
    }
    return offset;
  };
  // Keep sparse offsets rather than splitting a potentially large source into characters.
  const locate = (owner, text, point) => {
    const block = Math.floor(point / stride);
    const index = checkpoints.get(owner) ?? [0];
    checkpoints.set(owner, index);
    while (index.length <= block) {
      const offset = move(text, index.at(-1), stride);
      if (offset === null) return null;
      index.push(offset);
    }
    return move(text, index[block], point % stride);
  };
  const excerpts = (owner, text, start, end, base, caption) => {
    if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 || end <= start) {
      return notice("Exact source excerpt unavailable for these offsets.");
    }
    return pager(Math.ceil((end - start) / stride), 1, caption, (part) => {
      const from = start + part * stride;
      const to = Math.min(from + stride, end);
      const first = locate(owner, text, from);
      const last = locate(owner, text, to);
      if (first === null || last === null) return notice("Exact source excerpt unavailable.");
      const excerpt = element("div");
      excerpt.append(
        element("p", `Unicode codepoints ${spanLabel(base + from, base + to)}`, "subtext"),
        element("blockquote", text.slice(first, last)),
      );
      return excerpt;
    });
  };
  const passage = (identity) => {
    const retained = anchors.get(identity);
    const anchor = retained?.anchor;
    const result = section(anchor
      ? (retained.available ? "Exact selected quotation" : "Unverified retained quotation")
      : "Selected passage unavailable");
    result.append(metadata([
      ["Anchor ID", code(identity)],
      ["Document ID", code(anchor?.document_id)],
      ["Citation", citation(retained?.citation_eligibility)],
      ["Unicode span", anchor ? spanLabel(anchor.start, anchor.end) : "Unavailable"],
    ]));
    if (anchor) {
      result.append(excerpts(anchor, anchor.exact, 0, anchor.end - anchor.start, anchor.start, "quotation excerpts"));
    } else {
      result.append(notice("The snapshot has no retained quotation for this anchor."));
    }
    if (retained?.reasons.length) result.append(reasons(retained.reasons));
    return result;
  };
  const show = (heading, content, trigger) => {
    opener = trigger;
    title.textContent = heading;
    body.replaceChildren(content);
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  };
  dialog.addEventListener("close", () => {
    const target = opener?.isConnected ? opener : document.getElementById("overview");
    target?.focus({preventScroll: true});
    opener = null;
  });

  return {
    cells(row, status, cells, trigger) {
      const selected = status ? cells.filter((cell) => cell.status === status) : cells;
      const content = element("div");
      content.append(element("p", `${row.frameLabel} · ${selected.length} selected cells`, "subtext"));
      if (selected.length === 0) {
        content.append(notice("No cells match this chart selection."));
      } else {
        content.append(pager(selected.length, 3, "assessment cells", (index) => {
          const cell = selected[index];
          const result = passage(cell.anchor_id);
          result.append(metadata([
            ["Assessment state", label(labels.stateLabels, cell.status)],
            ["Cell citation", citation(cell.citation_eligibility)],
            ["Frame ID", code(cell.frame_id)],
            ["Position key", cell.position_key],
            ["Current judgments", cell.current_judgments],
            ["Historical judgments", cell.historical_judgments],
            ["Ambiguous judgments", cell.ambiguous_judgments],
            ["Authoring inquiry", cell.projection === "projected" ? `Another inquiry (${cell.origin_inquiry_id.slice(0, 12)}…), shown here by target and frame` : cell.projection === "authored_here" ? "This inquiry" : cell.projection === "origin_unknown" ? "Not recorded" : "No current judgment"],
            ["Per-passage status", String(cell.passage_status ?? "").replaceAll("_", " ")],
            ["Cited as witness for", cell.witness_for?.length ? cell.witness_for.map((id) => `${id.slice(0, 12)}…`).join(", ") : "None"],
            ["Witness outside this selection", cell.outside_witness_ids?.length ? cell.outside_witness_ids.map((id) => `${id.slice(0, 12)}…`).join(", ") : "None"],
          ]));
          return result;
        }));
      }
      show(`${row.positionLabel}${status ? ` · ${label(labels.stateLabels, status)}` : ""}`, content, trigger);
    },
    queue(item, trigger) {
      const content = element("div");
      content.append(element("p", item.detail), metadata([
        ["Category", label(labels.queueLabels, item.category)],
        ["Queue item ID", code(item.id)],
        ["Document", documents.get(item.document_id)?.label ?? "No selected document"],
        ["Document ID", code(item.document_id)],
        ["Frame ID", code(item.frame_id)],
        ["Position", item.position_key ?? "No selected position"],
        ["Distinct intervals", item.intervals],
        ["Codepoints in intervals", item.codepoints],
      ]));
      const source = sources.get(item.document_id);
      if (item.spans.length) {
        if (source?.available && typeof source.text === "string") {
          content.append(pager(item.spans.length, 2, "queue source intervals", (index) => {
            const {start, end} = item.spans[index];
            const result = section(`Source interval ${spanLabel(start, end)}`);
            result.append(excerpts(source, source.text, start, end, 0, "interval excerpts"));
            return result;
          }));
        } else {
          content.append(notice("Exact source excerpts for these intervals are unavailable."));
        }
      }
      const refs = section("Accountable records");
      if (item.record_ids.length) {
        refs.append(pager(item.record_ids.length, 4, "record references", (index) => {
          const id = item.record_ids[index];
          const reference = references.get(id);
          const action = actions.get(id);
          const result = element("div", "", "detail");
          result.append(metadata([
            ["Record ID", code(id)],
            ["Record kind", reference ? humanize(reference.kind) : "Unavailable in this snapshot"],
            ["Eligibility", reference ? citation(reference.eligibility?.state) : "Unavailable"],
            ...(action ? [
              ["Retained review status", humanize(action.status)],
              ["Retained outcomes", action.outcome_count],
              ["Verified outcomes", action.verified_outcome_count],
            ] : []),
          ]));
          if (reference?.eligibility?.reasons.length) {
            result.append(reasons(reference.eligibility.reasons));
          }
          if (anchors.has(id)) result.append(passage(id));
          return result;
        }));
      } else {
        refs.append(notice("No accountable record IDs were retained for this item."));
      }
      content.append(refs);
      show(item.title, content, trigger);
    },
    source(selected, gaps, passages, trigger) {
      const source = sources.get(selected.id);
      const record = source?.document;
      const content = element("div");
      content.append(metadata([
        ["Document ID", code(selected.id)],
        ["Source availability", selected.available ? "Available" : "Unavailable"],
        ["Citation", citation(selected.citation_eligibility)],
        ["Extracted Unicode codepoints", selected.text_codepoints],
        ["Source SHA-256", code(record?.source_sha256)],
        ["Text SHA-256", code(record?.text_sha256)],
        ["Parser", record ? `${record.parser.name} ${record.parser.version}` : "Unavailable"],
        ["Encoding", record?.parser.encoding],
        ["Normalization", record?.parser.normalization],
        ["Newline policy", record?.parser.newline_policy],
      ]));
      if (source?.reasons.length) content.append(reasons(source.reasons));
      const extracted = section("Exact extracted source");
      if (source?.available && typeof source.text === "string" && source.text_length !== null) {
        extracted.append(source.text_length
          ? excerpts(source, source.text, 0, source.text_length, 0, "source excerpts")
          : notice("The retained source has no extracted codepoints."));
      } else {
        extracted.append(notice("Exact extracted source text is unavailable in this snapshot."));
      }
      const selectedPassages = section("Selected passages");
      selectedPassages.append(passages.length
        ? pager(passages.length, 3, "selected passages", (index) => passage(passages[index].id))
        : notice("No selected passages belong to this source in the current filter."));
      const burden = section("Source gaps by position");
      const units = (value) => value
        ? `${value.intervals} intervals · ${value.codepoints} codepoints`
        : "Unavailable";
      burden.append(gaps.length ? pager(gaps.length, 6, "position gaps", (index) => {
        const gap = gaps[index];
        return metadata([
          ["Frame", frames.get(gap.frame_id)?.label ?? gap.frame_id],
          ["Position", positions.get(gap.frame_id)?.get(gap.position_key) ?? gap.position_key],
          ["Outside selected", units(gap.outside_selected)],
          ["Selected unassessed", units(gap.selected_unassessed)],
        ]);
      }) : notice("No gap contexts match this source and frame filter."));
      content.append(extracted, selectedPassages, burden);
      show(selected.label, content, trigger);
    },
  };
}
