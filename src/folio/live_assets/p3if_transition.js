/* Sparse P3IF snapshot geometry: categorical 3D, planar and table views, ordinal stages, and local citation review. */
(() => {
  "use strict";

  const AXES = [["properties", "Properties"], ["processes", "Processes"], ["perspectives", "Perspectives"]];
  const KINDS = ["framework", "property", "process", "perspective", "relationship"];
  const CHANGES = ["added", "removed", "modified"];
  const CAMERA = {yaw: -.58, pitch: -.32, zoom: 1};
  const PAGE_SIZE = 18;
  const HASH = /^[a-f0-9]{64}$/;
  const ROLES = Object.freeze({
    before: "Before (baseline)", after: "After (comparison)", both: "Before & After (shared source)",
  });
  const FRAME_NAMES = [ROLES.before, ROLES.after];
  const VIEWS = Object.freeze([
    {key: "3d", label: "3D", axes: [0, 1, 2]},
    {key: "properties-processes", label: "Properties × Processes", axes: [0, 1]},
    {key: "properties-perspectives", label: "Properties × Perspectives", axes: [0, 2]},
    {key: "processes-perspectives", label: "Processes × Perspectives", axes: [1, 2]},
    {key: "table", label: "Table"},
  ]);
  const CATEGORICAL = "Axes are categorical. Each Property, Process, and Perspective keeps one fixed rank in stable-ID order across both snapshots, so rank position and the distance between marks carry no measured meaning.";
  const ORDINAL = "Snapshot stage orders the baseline before the comparison as you selected them. The stage carries no calendar acquisition time or inferred intervening state: the interchange requires no timestamp for a snapshot, though a declaration may carry producer-supplied dates. FOLIO events appear on the UTC Recorded time strip in the workspace overview.";
  const number = new Intl.NumberFormat().format;
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const eventKey = (event) => `${event.kind}\u0000${event.id}`;

  function node(tag, text, className) {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    if (className) item.className = className;
    return item;
  }

  // Attribute names are fixed by this file; refuse anything that could run code or navigate.
  const UNSAFE_ATTRIBUTE = /^(?:on|href$|xlink:href$|src$|style$)/i;

  function svg(tag, attributes = {}, text) {
    const item = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attributes)) {
      if (UNSAFE_ATTRIBUTE.test(key)) throw new TypeError(`Refused SVG attribute: ${key}`);
      item.setAttribute(key, String(value));
    }
    if (text !== undefined) item.textContent = text;
    return item;
  }

  function button(text, action, label) {
    const item = node("button", text);
    item.type = "button";
    if (label) item.setAttribute("aria-label", label);
    item.addEventListener("click", action);
    return item;
  }

  function status() {
    const item = node("p", undefined, "muted p3if-status");
    item.setAttribute("role", "status");
    item.tabIndex = -1;
    return item;
  }

  function facts(rows) {
    const item = node("dl", undefined, "p3if-facts");
    for (const [label, value] of rows) {
      const detail = node("dd");
      detail.append(value);
      item.append(node("dt", label), detail);
    }
    return item;
  }

  function choice(label, options) {
    const wrapper = node("label", label);
    const field = node("select");
    for (const [value, title] of options) {
      const option = node("option", title);
      option.value = value;
      field.append(option);
    }
    wrapper.append(field);
    return {wrapper, field};
  }

  function eventLabel(event) {
    const status = event.change[0].toUpperCase() + event.change.slice(1);
    return `${status} ${event.kind} · ${event.id}`;
  }

  function sameCoordinates(left, right) {
    return left !== null && right !== null && left.every((value, index) => value === right[index]);
  }

  /* Pure role and placement helpers. They take plain data and are exported for direct checks. */

  function sideMatches(anchor, side) {
    const span = side?.span;
    return Boolean(span) && anchor?.document_id === side.document_id
      && anchor.start === span.start && anchor.end === span.end;
  }

  function anchorRole(anchor, evidence) {
    const before = sideMatches(anchor, evidence?.before);
    const after = sideMatches(anchor, evidence?.after);
    return before && after ? "both" : before ? "before" : after ? "after" : null;
  }

  function planeCounts(events, frame, axes) {
    const counts = {plotted: 0, baseLine: 0, unplaced: 0, absent: 0};
    for (const event of events) {
      const values = frame ? event.after : event.before;
      if (values === null) {
        counts.absent += 1;
        continue;
      }
      const declared = axes.filter((index) => values[index] !== null).length;
      if (!declared) counts.unplaced += 1;
      else {
        counts.plotted += 1;
        if (declared < axes.length) counts.baseLine += 1;
      }
    }
    return counts;
  }

  function sideSummary(side, anchors) {
    const anchor = anchors.find((item) => item.role === side.role || item.role === "both");
    return {
      name: side.name, import_id: side.import_id, document_id: side.document_id,
      pointer: side.span?.pointer ?? null, start: side.span?.start ?? null, end: side.span?.end ?? null,
      anchor_id: anchor?.anchor_id ?? null,
    };
  }

  function comparisonContext(evidence, anchors, activeRole) {
    const roles = anchors.map((anchor) => ({anchor_id: anchor.anchor_id, role: anchorRole(anchor, evidence)}))
      .filter((item) => item.role && HASH.test(item.anchor_id));
    return {
      framework_id: evidence.framework_id, event_id: evidence.event_id, kind: evidence.kind,
      change: evidence.change, rewired: evidence.rewired, fields: [...evidence.fields], active_role: activeRole,
      before: sideSummary({...evidence.before, role: "before"}, roles),
      after: sideSummary({...evidence.after, role: "after"}, roles),
    };
  }

  /* Geometry. */

  function projector(camera) {
    const cosYaw = Math.cos(camera.yaw), sinYaw = Math.sin(camera.yaw);
    const cosPitch = Math.cos(camera.pitch), sinPitch = Math.sin(camera.pitch);
    return (point) => {
      const [x, y, z] = point.map((value) => value - .5);
      const horizontal = x * cosYaw - z * sinYaw;
      const turned = x * sinYaw + z * cosYaw;
      const vertical = y * cosPitch - turned * sinPitch;
      const depth = y * sinPitch + turned * cosPitch;
      const scale = 665 * camera.zoom / (3.6 - depth);
      return [300 + horizontal * scale, 155 - vertical * scale, depth];
    };
  }

  const PLANE = {left: 92, right: 572, top: 24, bottom: 262};
  function planar(axes) {
    return (point) => [
      PLANE.left + point[axes[0]] * (PLANE.right - PLANE.left),
      PLANE.bottom - point[axes[1]] * (PLANE.bottom - PLANE.top),
      0,
    ];
  }

  function line(project, a, b, className) {
    const [x1, y1] = project(a);
    const [x2, y2] = project(b);
    return svg("line", {x1, y1, x2, y2, class: className});
  }

  function pointShape(change, radius) {
    if (change === "added") return svg("circle", {r: radius});
    if (change === "removed") return svg("rect", {x: -radius, y: -radius, width: 2 * radius, height: 2 * radius});
    return svg("path", {d: `M 0 ${-radius - 1} L ${radius + 1} 0 L 0 ${radius + 1} L ${-radius - 1} 0 Z`});
  }

  function exactCoordinates(values) {
    if (values === null) return "Absent from snapshot";
    if (values.every((value) => value === null)) return "No spatial endpoints declared";
    return values.map((value, index) => `${AXES[index][1]} ${value ?? "—"}`).join(" · ");
  }

  function mountScene(host, axes, {onSelect, reducedMotion}) {
    const canvas = svg("svg", {viewBox: "0 0 600 315", role: "group"});
    const stage = node("div", undefined, "p3if-transition-stage");
    stage.tabIndex = 0;
    stage.setAttribute("role", "group");
    const camera3d = node("div", undefined, "p3if-transition-controls");
    camera3d.setAttribute("role", "group");
    camera3d.setAttribute("aria-label", "3D camera");
    const legend = node("p", undefined, "p3if-transition-legend");
    const visibleStatus = node("p", undefined, "muted p3if-transition-plot-note");
    visibleStatus.setAttribute("role", "status");
    const tableHost = node("div", undefined, "p3if-transition-table-wrap");
    tableHost.hidden = true;
    stage.append(canvas, tableHost, camera3d, legend, visibleStatus);
    host.append(stage);

    for (const [change, label] of [["added", "● Added"], ["removed", "■ Removed"], ["modified", "◆ Modified"]]) {
      legend.append(node("span", label, `p3if-transition-key-${change}`));
    }
    legend.append(node("span", "┄ Selected rewire (ghost marks the other stage)"));
    const coordinates = AXES.map(([key]) => new Map(axes[key].map((id, index, list) => [id, (index + 1) / list.length])));
    const corners = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1], [1, 1, 1]];
    const edges = [[0, 1], [0, 2], [0, 4], [1, 3], [1, 5], [2, 3], [2, 6], [3, 7], [4, 5], [4, 6], [5, 7], [6, 7]];
    const vector = (values) => values?.map((id, index) => id === null ? 0 : coordinates[index].get(id) ?? 0);
    let camera = {...CAMERA};
    let animation = 0;
    let drag;
    let view = VIEWS[0];
    let visible = [];
    let selected = null;
    let frame = 0;
    let blend = null;
    let plotted = [];
    let table;

    const declaredOn = (values, plane) => values !== null && values !== undefined && plane.some((index) => values[index] !== null);

    function stageLabel() {
      return blend === null ? FRAME_NAMES[frame] : `${ROLES.before} to ${ROLES.after}`;
    }

    function markLabel(event, values) {
      const role = stageLabel();
      return `${eventLabel(event)}. ${role}: ${exactCoordinates(values)}.${event.rewired ? " Rewired relationship." : ""}${event === selected ? " Selected." : ""}`;
    }

    function axisFrame3d(project) {
      const grid = edges.map(([a, b], index) => line(project, corners[a], corners[b], index < 3 ? "p3if-transition-axis" : "p3if-transition-grid"));
      const labels = [1, 2, 4].map((corner, index) => {
        const [x, y] = project(corners[corner]);
        return svg("text", {x, y: y - 9, class: "p3if-transition-axis-label", "text-anchor": "middle"}, AXES[index][1]);
      });
      return {under: grid, over: labels};
    }

    function axisFramePlanar(plane) {
      const [xAxis, yAxis] = plane;
      const items = [];
      const ticks = (index, horizontal) => {
        const size = axes[AXES[index][0]].length;
        const step = size <= 24 ? 1 : Math.ceil(size / 6);
        for (let rank = step; rank <= size; rank += step) {
          const share = rank / size;
          items.push(horizontal
            ? svg("line", {x1: PLANE.left + share * (PLANE.right - PLANE.left), x2: PLANE.left + share * (PLANE.right - PLANE.left), y1: PLANE.top, y2: PLANE.bottom, class: "p3if-transition-grid"})
            : svg("line", {x1: PLANE.left, x2: PLANE.right, y1: PLANE.bottom - share * (PLANE.bottom - PLANE.top), y2: PLANE.bottom - share * (PLANE.bottom - PLANE.top), class: "p3if-transition-grid"}));
        }
      };
      ticks(xAxis, true);
      ticks(yAxis, false);
      items.push(svg("line", {x1: PLANE.left, y1: PLANE.bottom, x2: PLANE.right, y2: PLANE.bottom, class: "p3if-transition-axis"}),
        svg("line", {x1: PLANE.left, y1: PLANE.bottom, x2: PLANE.left, y2: PLANE.top, class: "p3if-transition-axis"}));
      const labels = [
        svg("text", {x: (PLANE.left + PLANE.right) / 2, y: 300, class: "p3if-transition-axis-label", "text-anchor": "middle"},
          `${AXES[xAxis][1]} · categorical ID rank`),
        svg("text", {x: 20, y: (PLANE.top + PLANE.bottom) / 2, class: "p3if-transition-axis-label", "text-anchor": "middle",
          transform: `rotate(-90 20 ${(PLANE.top + PLANE.bottom) / 2})`}, `${AXES[yAxis][1]} · categorical ID rank`),
        svg("text", {x: PLANE.left - 6, y: PLANE.bottom + 15, class: "p3if-transition-base-label", "text-anchor": "end"}, "Unspecified"),
      ];
      return {under: items, over: labels};
    }

    function position(event, project) {
      const before = vector(event.before);
      const after = vector(event.after);
      if (blend === null) return frame ? after : before;
      if (before && after) return before.map((value, index) => value + (after[index] - value) * blend);
      return blend < .5 ? before : after;
    }

    function drawPlot() {
      animation = 0;
      const plane = view.axes;
      const project = view.key === "3d" ? projector(camera) : planar(plane);
      const frameItems = view.key === "3d" ? axisFrame3d(project) : axisFramePlanar(plane);
      const focused = canvas.contains(document.activeElement) ? document.activeElement.dataset.key : undefined;
      const marks = [];
      const keyed = new Map();
      let track = [];
      plotted = [];
      for (const event of visible) {
        const values = blend === null ? (frame ? event.after : event.before) : (blend < .5 ? event.before ?? event.after : event.after ?? event.before);
        const peer = frame ? event.before : event.after;
        const highlighted = selected === event;
        if (blend === null && highlighted && event.rewired && declaredOn(values, plane) && declaredOn(peer, plane)) {
          const here = project(vector(values));
          const there = project(vector(peer));
          if (Math.hypot(here[0] - there[0], here[1] - there[1]) > .5 || !sameCoordinates(values, peer)) {
            track = [
              line(project, vector(event.before), vector(event.after), "p3if-transition-track"),
              svg("circle", {cx: there[0], cy: there[1], r: 7, class: "p3if-transition-ghost"}),
            ];
          }
        }
        if (!declaredOn(values, plane)) continue;
        const point = position(event, project);
        if (!point) continue;
        plotted.push(event);
        const [x, y, depth] = project(point);
        const key = eventKey(event);
        const mark = svg("g", {
          class: `p3if-transition-point p3if-transition-${event.change}${highlighted ? " is-selected" : ""}`,
          transform: `translate(${x.toFixed(2)} ${y.toFixed(2)})`, tabindex: 0, role: "button",
          "aria-label": markLabel(event, values), "aria-pressed": String(highlighted), "data-key": key,
        });
        mark.append(svg("circle", {r: 14, class: "p3if-transition-hit"}),
          pointShape(event.change, highlighted ? 8 : 6), svg("title", {}, eventLabel(event)));
        mark.addEventListener("click", () => onSelect(event, true));
        mark.addEventListener("keydown", (key) => {
          if (key.key !== "Enter" && key.key !== " ") return;
          key.preventDefault();
          onSelect(event, true);
        });
        keyed.set(key, mark);
        marks.push({mark, depth: highlighted ? Number.POSITIVE_INFINITY : depth});
      }
      marks.sort((a, b) => a.depth - b.depth);
      const under = svg("g", {"aria-hidden": "true"});
      under.append(...frameItems.under, ...track);
      const over = svg("g", {"aria-hidden": "true"});
      over.append(...frameItems.over);
      canvas.replaceChildren(under, ...marks.map(({mark}) => mark), over);
      canvas.setAttribute("aria-label", `${view.label} change marks · ${stageLabel()} · ${number(plotted.length)} focusable ${plotted.length === 1 ? "mark" : "marks"}`);
      if (focused) keyed.get(focused)?.focus({preventScroll: true});
      const counts = planeCounts(visible, blend === null ? frame : Number(blend >= .5), plane);
      const where = view.key === "3d" ? "in the 3D space" : `on the ${view.label} plane`;
      let label = `${stageLabel()} · ${number(counts.plotted)} of ${number(visible.length)} ${visible.length === 1 ? "change on this page is" : "changes on this page are"} plotted ${where}.`;
      if (counts.baseLine) label += ` ${number(counts.baseLine)} ${counts.baseLine === 1 ? "sits" : "sit"} on an Unspecified base ${view.key === "3d" ? "plane" : "line"} because an axis is not declared.`;
      if (counts.unplaced) label += ` ${number(counts.unplaced)} ${counts.unplaced === 1 ? "declares" : "declare"} no coordinate ${view.key === "3d" ? "on any axis" : "on this plane"} (null).`;
      if (counts.absent) label += ` ${number(counts.absent)} ${counts.absent === 1 ? "is" : "are"} absent from this snapshot.`;
      if (visibleStatus.textContent !== label) visibleStatus.textContent = label;
    }

    function drawTable() {
      animation = 0;
      plotted = [...visible];
      if (!table) {
        table = node("table", undefined, "p3if-transition-table");
        tableHost.replaceChildren(table);
      }
      const caption = node("caption", `Changes on this page · ${number(visible.length)} rows · coordinates are categorical stable IDs`);
      const head = node("thead");
      const headRow = node("tr");
      for (const title of ["Kind", "Stable ID", "Change", `${ROLES.before} coordinate`, `${ROLES.after} coordinate`, "Changed fields", "Select"]) {
        const cell = node("th", title);
        cell.scope = "col";
        headRow.append(cell);
      }
      head.append(headRow);
      const body = node("tbody");
      const focused = table.contains(document.activeElement) ? document.activeElement.dataset.key : undefined;
      let restore;
      for (const event of visible) {
        const row = node("tr");
        if (event === selected) row.setAttribute("aria-current", "true");
        const id = node("th", undefined);
        id.scope = "row";
        id.append(node("code", event.id));
        const change = node("td", event.change);
        if (event.rewired) change.append(node("span", " · Rewired", "p3if-transition-badge"));
        const select = button(event === selected ? "Selected" : "Select", () => onSelect(event, true), `Select ${eventLabel(event)}`);
        select.setAttribute("aria-pressed", String(event === selected));
        select.dataset.key = eventKey(event);
        if (select.dataset.key === focused) restore = select;
        const action = node("td");
        action.append(select);
        row.append(node("td", event.kind), id, change, node("td", exactCoordinates(event.before)),
          node("td", exactCoordinates(event.after)), node("td", event.fields.length ? event.fields.join(", ") : "Whole declaration"), action);
        body.append(row);
      }
      table.replaceChildren(caption, head, body);
      restore?.focus({preventScroll: true});
      const label = `Table · ${number(visible.length)} changes on this page with ${ROLES.before} and ${ROLES.after} coordinates.`;
      if (visibleStatus.textContent !== label) visibleStatus.textContent = label;
    }

    function draw() {
      if (view.key === "table") drawTable();
      else drawPlot();
    }

    function schedule() {
      if (!animation) animation = requestAnimationFrame(draw);
    }

    function turn(yaw, pitch) {
      if (view.key !== "3d") return;
      camera.yaw += yaw;
      camera.pitch = clamp(camera.pitch + pitch, -1.3, 1.3);
      schedule();
    }

    function zoom(amount) {
      if (view.key !== "3d") return;
      camera.zoom = clamp(camera.zoom + amount, .72, 1.36);
      schedule();
    }

    const actions = [
      ["ArrowLeft", "←", "Rotate P3IF space left", () => turn(-.24, 0)],
      ["ArrowRight", "→", "Rotate P3IF space right", () => turn(.24, 0)],
      ["ArrowUp", "↑", "Tilt P3IF space up", () => turn(0, -.19)],
      ["ArrowDown", "↓", "Tilt P3IF space down", () => turn(0, .19)],
      ["+", "+", "Zoom P3IF space in", () => zoom(.13)],
      ["-", "−", "Zoom P3IF space out", () => zoom(-.13)],
      ["0", "Reset view", "Reset P3IF camera", () => { camera = {...CAMERA}; schedule(); }],
    ];
    for (const [, text, label, action] of actions) camera3d.append(button(text, action, label));
    stage.addEventListener("keydown", (event) => {
      if (view.key !== "3d" || event.target !== stage) return;
      const action = actions.find(([key]) => key === event.key || (key === "+" && event.key === "="));
      if (!action) return;
      event.preventDefault();
      action[3]();
    });
    canvas.addEventListener("pointerdown", (event) => {
      if (view.key !== "3d" || event.button !== 0 || event.target.closest(".p3if-transition-point")) return;
      drag = {id: event.pointerId, x: event.clientX, y: event.clientY};
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (event.pointerId !== drag?.id) return;
      turn((event.clientX - drag.x) * .012, (event.clientY - drag.y) * .012);
      drag.x = event.clientX;
      drag.y = event.clientY;
    });
    canvas.addEventListener("lostpointercapture", () => { drag = undefined; });

    function setView(key) {
      view = VIEWS.find((item) => item.key === key) ?? VIEWS[0];
      const isTable = view.key === "table";
      canvas.style.display = isTable ? "none" : "";
      tableHost.hidden = !isTable;
      legend.hidden = isTable;
      camera3d.hidden = view.key !== "3d";
      stage.classList.toggle("is-planar", view.key !== "3d");
      stage.setAttribute("aria-label", view.key === "3d"
        ? "P3IF change space in 3D. With this region focused, arrow keys rotate, plus or minus zooms, and zero resets. Tab to a mark and press Enter or Space to select it."
        : isTable ? "P3IF change table with baseline and comparison coordinates."
          : `P3IF ${view.label} plane. Tab to a mark and press Enter or Space to select it.`);
      schedule();
    }

    return {
      setView,
      view: () => view.key,
      navigable: () => [...plotted],
      draw(events, active, ordinal, progress = null) {
        visible = events;
        selected = active;
        frame = ordinal;
        blend = progress;
        if (progress !== null && !reducedMotion()) {
          if (animation) cancelAnimationFrame(animation);
          animation = 0;
          draw();
        } else schedule();
      },
      plotNow() {
        if (animation) cancelAnimationFrame(animation);
        draw();
      },
      destroy() { if (animation) cancelAnimationFrame(animation); },
    };
  }

  function citationCard(label, side, inspectSide) {
    const card = node("article", undefined, "p3if-transition-citation");
    card.append(node("h6", `${label} · ${side.name}`), facts([
      ["Import ID", node("code", side.import_id)],
      ["Document ID", node("code", side.document_id)],
      ["Structure ID", node("code", side.structure_id)],
      ["Original SHA-256", node("code", side.source_sha256)],
      ["Exact text SHA-256", node("code", side.text_sha256)],
      ["Interchange SHA-256", node("code", side.semantic_sha256)],
      ["Parser replay", `${side.parser.name} ${side.parser.version} · ${side.parser.encoding} · normalization ${side.parser.normalization} · newlines ${side.parser.newline_policy}`],
    ]));
    const links = node("div", undefined, "p3if-transition-controls");
    links.append(button("Inspect import", () => inspectSide(side.import_id)),
      button("Inspect source document", () => inspectSide(side.document_id)));
    card.append(links);
    if (!side.span) {
      card.append(node("p", "Verified absence: this snapshot declares no entry with this kind and stable ID.", "muted"));
      return card;
    }
    const span = side.span;
    const quote = node("details");
    quote.append(node("summary", span.preview_truncated ? "Exact source excerpt (preview clipped)" : "Exact source quotation"),
      facts([
        ["JSON Pointer", node("code", span.pointer)],
        ["Unicode codepoints", `[${number(span.start)}, ${number(span.end)})`],
        ["UTF-8 bytes", `[${number(span.start_byte)}, ${number(span.end_byte)})`],
        ["Full quotation SHA-256", node("code", span.quote_sha256)],
      ]),
      node("pre", span.exact));
    quote.open = true;
    card.append(quote);
    return card;
  }

  function mount(host, {result, api, post, inspect, canWrite, useInInquiry, onChanged, signal}) {
    const {transition: data, before_import_id: before, after_import_id: after} = result;
    const heading = node("h4", "Snapshot changes across categorical axes and ordered stages");
    host.className = "p3if-transition";
    host.append(heading, node("p", `${ORDINAL} ${CATEGORICAL}`, "muted p3if-transition-semantics"));
    if (!data.events.length) {
      host.append(node("p", "These snapshots have no declared changes to plot or cite.", "notice"));
      return {destroy() {}};
    }
    const motionQuery = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    let motionChosen = false;
    const stats = node("dl", undefined, "p3if-transition-counts");
    const windowControls = node("div", undefined, "p3if-transition-controls p3if-transition-window");
    const windowStatus = status();
    const windowCaption = status();
    const previousWindow = button("Previous change window", () => void loadWindow(windowBack.at(-1), windowBack.slice(0, -1)));
    const nextWindow = button("Next change window", () => void loadWindow(currentWindow.next_offset, [...windowBack, currentWindow.offset]));
    windowControls.append(previousWindow, windowCaption, nextWindow, windowStatus);
    host.append(windowControls, stats);
    const frameLabel = node("label", "Snapshot stage (ordered, not dated)", "p3if-transition-scrub");
    const scrubber = node("input");
    scrubber.type = "range";
    scrubber.min = "0";
    scrubber.max = "1";
    scrubber.step = "1";
    scrubber.value = "0";
    frameLabel.append(scrubber);
    const timeControls = node("div", undefined, "p3if-transition-time");
    timeControls.setAttribute("role", "group");
    timeControls.setAttribute("aria-label", "Snapshot stage");
    const motionLabel = node("label", undefined, "p3if-transition-motion");
    const motion = node("input");
    motion.type = "checkbox";
    motion.checked = Boolean(motionQuery?.matches);
    motionLabel.append(motion, " Reduce motion");
    const frameCaption = status();
    const viewControls = node("div", undefined, "p3if-transition-views");
    viewControls.setAttribute("role", "group");
    viewControls.setAttribute("aria-label", "Change view");
    const markControls = node("div", undefined, "p3if-transition-controls p3if-transition-marks");
    markControls.setAttribute("role", "group");
    markControls.setAttribute("aria-label", "Mark navigation");
    const markStatus = status();
    const filters = node("div", undefined, "p3if-transition-filters");
    const kind = choice("Kind", [["", "All declaration kinds"], ...KINDS.map((key) => [key, key])]);
    const change = choice("Change", [["", "All change types"], ...CHANGES.map((key) => [key, key]), ["rewired", "rewired"]]);
    const queryLabel = node("label", "Filter changes");
    const query = node("input");
    query.type = "search";
    query.maxLength = 200;
    query.placeholder = "Stable ID or changed field";
    queryLabel.append(query);
    filters.append(kind.wrapper, change.wrapper, queryLabel);
    const view = node("div");
    const log = node("ul", undefined, "p3if-transition-log");
    const navigation = node("div", undefined, "p3if-transition-controls");
    const pageCaption = status();
    const selection = node("section", undefined, "p3if-transition-selection");
    selection.tabIndex = -1;
    selection.hidden = true;
    selection.setAttribute("aria-label", "Selected change");
    let timer = 0;
    let tween = 0;
    let frame = 0;
    let page = 0;
    let currentWindow = result;
    let windowBack = [];
    let windowRequest;
    let filtered = data.events;
    let visible = [];
    let selected = null;
    let evidenceRequest;
    let selectedEvidence;
    let receipt;
    let pinning = false;
    let destroyed = false;
    const active = () => !destroyed && !signal?.aborted && host.isConnected;
    const reduced = () => motion.checked;

    function updateFrame(index, progress = null) {
      frame = index;
      scrubber.value = String(frame);
      scrubber.setAttribute("aria-valuetext", `${FRAME_NAMES[frame]} · stage ${frame + 1} of 2`);
      frameCaption.textContent = `${FRAME_NAMES[frame]} · ordered stage ${frame + 1} of 2 · no calendar date`;
      beforeButton.setAttribute("aria-pressed", String(frame === 0));
      afterButton.setAttribute("aria-pressed", String(frame === 1));
      scene.draw(visible, selected, frame, progress);
    }

    function stop() {
      clearTimeout(timer);
      cancelAnimationFrame(tween);
      timer = 0;
      tween = 0;
      play.textContent = "Play snapshot sequence";
      play.setAttribute("aria-pressed", "false");
    }

    function jump(index) { stop(); updateFrame(index); }

    function playback() {
      if (timer || tween) {
        stop();
        updateFrame(frame);
        return;
      }
      updateFrame(0);
      play.textContent = "Pause snapshot sequence";
      play.setAttribute("aria-pressed", "true");
      timer = window.setTimeout(() => {
        timer = 0;
        if (!active()) return;
        if (reduced()) {
          stop();
          updateFrame(1);
          return;
        }
        const started = performance.now();
        const step = (now) => {
          if (!active()) return;
          const progress = clamp((now - started) / 650, 0, 1);
          if (progress >= 1) {
            stop();
            updateFrame(1);
            return;
          }
          scene.draw(visible, selected, 0, progress);
          tween = requestAnimationFrame(step);
        };
        tween = requestAnimationFrame(step);
      }, 900);
    }

    const beforeButton = button(ROLES.before, () => jump(0));
    const afterButton = button(ROLES.after, () => jump(1));
    const play = button("Play snapshot sequence", playback);
    play.setAttribute("aria-pressed", "false");
    scrubber.addEventListener("input", () => jump(Number(scrubber.value)));
    function settleReducedMotion() {
      if (reduced() && tween) {
        stop();
        updateFrame(1);
      }
    }

    function followMotionPreference(event) {
      if (motionChosen) return;
      motion.checked = event.matches;
      settleReducedMotion();
    }

    motion.addEventListener("change", () => {
      motionChosen = true;
      settleReducedMotion();
    });
    motionQuery?.addEventListener?.("change", followMotionPreference);
    timeControls.append(beforeButton, frameLabel, afterButton, play, motionLabel, frameCaption);

    const scene = mountScene(view, data.axes, {onSelect: selectEvent, reducedMotion: reduced});
    const viewButtons = VIEWS.map((item) => {
      const control = button(item.label, () => chooseView(item.key, control));
      control.setAttribute("aria-pressed", String(item.key === "3d"));
      control.dataset.view = item.key;
      return control;
    });
    viewControls.append(...viewButtons);
    const previousMark = button("Previous mark", () => stepMark(-1));
    const nextMark = button("Next mark", () => stepMark(1));
    markControls.append(previousMark, nextMark, markStatus);
    const previous = button("Previous change page", () => move(-1));
    const next = button("Next change page", () => move(1));
    navigation.append(previous, pageCaption, next);
    host.append(timeControls, viewControls, markControls, view, selection, node("h5", "Snapshot change log"), filters, log, navigation);

    function chooseView(key, control) {
      for (const item of viewButtons) item.setAttribute("aria-pressed", String(item === control));
      scene.setView(key);
      scene.draw(visible, selected, frame);
      const chosen = VIEWS.find((item) => item.key === key) ?? VIEWS[0];
      markStatus.textContent = `${chosen.label} view shown · ${FRAME_NAMES[frame]}.`;
    }

    function stepMark(delta) {
      scene.plotNow();
      const marks = scene.navigable();
      if (!marks.length) {
        markStatus.textContent = scene.view() === "table"
          ? "No changes on this page."
          : `No marks are plotted in this view at ${FRAME_NAMES[frame]}. Try another view, stage, or the Table.`;
        return;
      }
      const index = marks.indexOf(selected);
      const target = marks[index < 0 ? (delta > 0 ? 0 : marks.length - 1) : (index + delta + marks.length) % marks.length];
      selectEvent(target, false);
      markStatus.textContent = `Mark ${number(marks.indexOf(target) + 1)} of ${number(marks.length)} · ${eventLabel(target)}`;
    }

    function renderPage() {
      visible = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
      const start = page * PAGE_SIZE + 1;
      previous.disabled = page === 0;
      next.disabled = page * PAGE_SIZE + visible.length >= filtered.length;
      pageCaption.textContent = filtered.length
        ? `${number(start)}–${number(start + visible.length - 1)} of ${number(filtered.length)} changes`
        : "No changes match these filters.";
      const focusedKey = log.contains(document.activeElement) ? document.activeElement.dataset.key : undefined;
      let restore;
      log.replaceChildren(...visible.map((event) => {
        const row = node("li");
        const select = button(eventLabel(event), () => selectEvent(event, true));
        select.setAttribute("aria-pressed", String(event === selected));
        select.dataset.key = eventKey(event);
        if (select.dataset.key === focusedKey) restore = select;
        row.append(select);
        if (event.rewired) row.append(node("span", "Rewired", "p3if-transition-badge"));
        return row;
      }));
      restore?.focus({preventScroll: true});
      scene.draw(visible, selected, frame);
    }

    function move(delta) {
      page += delta;
      renderPage();
      if ((delta < 0 ? previous : next).disabled) pageCaption.focus();
    }

    function applyFilters() {
      const search = query.value.trim().toLowerCase();
      filtered = currentWindow.transition.events.filter((event) => (!kind.field.value || event.kind === kind.field.value)
        && (!change.field.value || event.change === change.field.value || (change.field.value === "rewired" && event.rewired))
        && (!search || event.id.toLowerCase().includes(search) || event.fields.some((field) => field.toLowerCase().includes(search))));
      page = 0;
      renderPage();
    }

    function renderWindow() {
      const {offset, next_offset: nextOffset, total, transition} = currentWindow;
      previousWindow.disabled = !windowBack.length;
      nextWindow.disabled = nextOffset === null;
      windowCaption.textContent = offset || nextOffset !== null
        ? `Loaded changes ${number(offset + 1)}–${number(offset + transition.events.length)} of ${number(total)}. Filters and counts apply to this window.`
        : `${number(total)} declared changes`;
      const totals = Object.fromEntries(CHANGES.map((change) => [change, 0]));
      let rewired = 0;
      for (const event of transition.events) {
        totals[event.change] += 1;
        rewired += Number(event.rewired);
      }
      stats.replaceChildren(...Object.entries({...totals, rewired}).map(([label, value]) => {
        const stat = node("div");
        stat.append(node("dt", label), node("dd", number(value)));
        return stat;
      }));
      applyFilters();
    }

    async function loadWindow(offset, back) {
      if (!active() || windowRequest || !Number.isInteger(offset)) return;
      const request = new AbortController();
      windowRequest = request;
      previousWindow.disabled = nextWindow.disabled = true;
      windowStatus.textContent = "Loading the exact change window…";
      try {
        const nextResult = await api(`/api/p3if-transition/${before}`, {against: after, offset}, request.signal);
        if (!active() || request.signal.aborted) return;
        const next = nextResult.transition;
        if (nextResult.before_import_id !== before || nextResult.after_import_id !== after
            || next.framework_id !== data.framework_id || next.before_sha256 !== data.before_sha256
            || next.after_sha256 !== data.after_sha256 || nextResult.offset !== offset
            || nextResult.total !== result.total || AXES.some(([key]) =>
              next.axes[key].length !== data.axes[key].length || next.axes[key].some((id, index) => id !== data.axes[key][index]))) {
          throw new Error("The change window did not match the selected snapshot identities.");
        }
        evidenceRequest?.abort();
        selected = null;
        selectedEvidence = undefined;
        receipt = undefined;
        selection.hidden = true;
        selection.replaceChildren();
        currentWindow = nextResult;
        windowBack = back;
        windowStatus.textContent = "";
        renderWindow();
        windowCaption.focus();
      } catch (failure) {
        if (active() && !request.signal.aborted) {
          windowStatus.textContent = failure.message;
          renderWindow();
          windowStatus.focus();
        }
      } finally {
        windowRequest = undefined;
      }
    }

    kind.field.addEventListener("change", applyFilters);
    change.field.addEventListener("change", applyFilters);
    query.addEventListener("input", applyFilters);

    function matchingEvidence(evidence, event) {
      return evidence.framework_id === data.framework_id && evidence.kind === event.kind
        && evidence.event_id === event.id && evidence.change === event.change && evidence.rewired === event.rewired
        && evidence.fields.length === event.fields.length && evidence.fields.every((field, index) => field === event.fields[index])
        && evidence.before.import_id === before && evidence.before.semantic_sha256 === data.before_sha256
        && evidence.after.import_id === after && evidence.after.semantic_sha256 === data.after_sha256;
    }

    function roleOfIdentity(id, evidence) {
      const inBefore = id === evidence.before.import_id || id === evidence.before.document_id;
      const inAfter = id === evidence.after.import_id || id === evidence.after.document_id;
      return inBefore && inAfter ? "both" : inBefore ? "before" : inAfter ? "after" : null;
    }

    function inspectWithRoles(id, role, evidence = selectedEvidence) {
      if (!evidence) return inspect(id);
      return inspect(id, "record", {}, {comparison: comparisonContext(evidence, receipt?.anchors ?? [], role)});
    }

    function selectEvent(event, focus = false) {
      if (selected === event) {
        if (focus) selection.focus();
        return;
      }
      evidenceRequest?.abort();
      selected = event;
      selectedEvidence = undefined;
      receipt = undefined;
      renderPage();
      const title = node("h5", eventLabel(event));
      const details = facts([
        [`${ROLES.before} coordinate`, exactCoordinates(event.before)],
        [`${ROLES.after} coordinate`, exactCoordinates(event.after)],
        ["Changed fields", event.fields.length ? event.fields.join(", ") : "Whole declaration"],
        ["Relationship endpoints", event.rewired ? "Rewired between stages" : "Not rewired"],
      ]);
      const actions = node("div", undefined, "p3if-transition-controls");
      const note = status();
      const proof = node("div", undefined, "p3if-transition-provenance");
      const provenance = button("Show exact change provenance", () => void loadEvidence(event, note, proof, actions, provenance));
      actions.append(provenance);
      selection.replaceChildren(title, details, actions, note, proof);
      selection.hidden = false;
      if (focus) selection.focus();
    }

    function showDraftAction(event, note, actions, draft) {
      const use = button("Add change evidence to inquiry draft", () => {
        if (!active() || selected !== event || !canWrite()) return;
        if (useInInquiry(draft)) note.textContent = "Change evidence selected in the inquiry draft. Complete the inquiry in Author workspace and choose Create inquiry.";
        else note.textContent = "The inquiry draft could not accept this selection. Review the authoring limits and try again.";
      });
      use.className = "p3if-primary";
      actions.append(use);
      const anchorList = node("ul", undefined, "p3if-transition-anchors");
      anchorList.setAttribute("aria-label", "Retained exact anchors by snapshot role");
      for (const anchor of draft.anchors) {
        const role = anchorRole(anchor, draft.evidence);
        const label = role ? ROLES[role] : "unmatched role";
        const row = node("li");
        row.append(button(`Inspect retained ${label} anchor`, () => inspectWithRoles(anchor.anchor_id, role, draft.evidence)),
          node("code", anchor.anchor_id.slice(0, 12)),
          node("span", ` · [${number(anchor.start)}, ${number(anchor.end)})`, "muted"));
        if (!role) row.append(node("span", " · Its span matches neither replayed side. Inspect it before use.", "notice"));
        anchorList.append(row);
      }
      for (const side of ["before", "after"]) {
        if (!draft.evidence[side].span) {
          anchorList.append(node("li", `${ROLES[side]} · verified absence, no anchor retained`, "muted"));
        }
      }
      actions.after(anchorList);
      use.focus();
    }

    async function pinEvidence(event, note, actions, pin) {
      if (!active() || selected !== event || !selectedEvidence || receipt || !canWrite()) return;
      if (pinning) {
        note.textContent = "A previous anchor request is still finishing. Try again shortly.";
        return;
      }
      // Selecting the same event again creates a new set of controls.
      const currentSelection = () => active() && selected === event && selection.contains(pin);
      pinning = true;
      pin.disabled = true;
      note.textContent = "Replaying sources and retaining exact anchors…";
      try {
        const draft = await post("/api/authoring/p3if-change", {
          before_import_id: before, after_import_id: after, kind: event.kind, event_id: event.id,
        });
        void onChanged();
        if (!currentSelection()) return;
        if (!matchingEvidence(draft.evidence, event)) throw new Error("The retained evidence did not match the selected change.");
        receipt = draft;
        pin.remove();
        note.textContent = `${number(draft.anchors.length)} exact anchors retained. Next: add them to the inquiry draft.`;
        showDraftAction(event, note, actions, draft);
      } catch (failure) {
        if (currentSelection()) {
          note.textContent = failure.message;
          pin.disabled = false;
        }
      } finally {
        pinning = false;
      }
    }

    async function loadEvidence(event, note, proof, actions, provenance) {
      evidenceRequest?.abort();
      const request = new AbortController();
      evidenceRequest = request;
      provenance.disabled = true;
      note.textContent = "Replaying retained snapshot sources…";
      try {
        const evidence = await api(`/api/p3if-change/${before}`, {against: after, kind: event.kind, event_id: event.id}, request.signal);
        if (request.signal.aborted || !active() || selected !== event) return;
        if (!matchingEvidence(evidence, event)) throw new Error("The provenance did not match the selected snapshots and change.");
        selectedEvidence = evidence;
        const open = (fallback) => (id) => inspectWithRoles(id, roleOfIdentity(id, evidence) ?? fallback, evidence);
        proof.replaceChildren(node("h6", "Exact change provenance"),
          citationCard(ROLES.before, evidence.before, open("before")), citationCard(ROLES.after, evidence.after, open("after")));
        provenance.remove();
        note.textContent = "Both retained sources replayed successfully.";
        if (canWrite()) {
          const pin = button("Retain exact change anchors", () => void pinEvidence(event, note, actions, pin));
          actions.append(pin);
          pin.focus();
        } else {
          note.textContent += " Enable local authoring to retain these anchors and prepare an inquiry.";
          note.focus();
        }
      } catch (failure) {
        if (!request.signal.aborted && active() && selected === event) {
          note.textContent = failure.message;
          provenance.disabled = false;
        }
      }
    }

    updateFrame(0);
    renderWindow();
    return {destroy() {
      destroyed = true;
      motionQuery?.removeEventListener?.("change", followMotionPreference);
      stop();
      evidenceRequest?.abort();
      windowRequest?.abort();
      scene.destroy();
    }};
  }

  window.FolioP3IFTransition = Object.freeze({mount, anchorRole, planeCounts, comparisonContext, ROLES, VIEWS});
})();
