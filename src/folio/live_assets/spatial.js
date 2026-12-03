/* Bounded, dependency-free workspace geometry and recorded event playback. */
(() => {
  "use strict";

  const SVG = "http://www.w3.org/2000/svg";
  const SCENE = { width: 590, height: 340 };
  const AXES = [
    { field: "anchor_count", label: "Anchors" },
    { field: "inquiry_count", label: "Inquiries" },
    { field: "assessment_count", label: "Assessments" },
  ];
  const PLANES = { XY: [0, 1], XZ: [0, 2], YZ: [1, 2] };
  const INITIAL_CAMERA = { yaw: 0.60, pitch: -0.31, zoom: 1 };
  const number = new Intl.NumberFormat("en").format;
  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

  function html(tag, text, className) {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    if (className) item.className = className;
    return item;
  }

  // Attribute names are fixed by this file; refuse anything that could run code or navigate.
  const UNSAFE_ATTRIBUTE = /^(?:on|href$|xlink:href$|src$|style$)/i;

  function attributes(element, values) {
    for (const [name, value] of Object.entries(values)) {
      if (UNSAFE_ATTRIBUTE.test(name)) throw new TypeError(`Refused SVG attribute: ${name}`);
      element.setAttribute(name, value);
    }
    return element;
  }

  function svg(tag, values, text) {
    const item = attributes(document.createElementNS(SVG, tag), values);
    if (text !== undefined) item.textContent = text;
    return item;
  }

  function button(text, label, action) {
    const item = html("button", text);
    item.type = "button";
    if (label) item.setAttribute("aria-label", label);
    item.addEventListener("click", action);
    return item;
  }

  function extent(points, field) {
    const maximum = Math.max(1, ...points.map((point) => point[field]));
    const magnitude = 10 ** Math.max(0, Math.floor(Math.log10(maximum / 4)));
    const step = [1, 2, 5, 10].map((value) => value * magnitude)
      .find((value) => value >= maximum / 4);
    const top = Math.ceil(maximum / step) * step;
    return { top, ticks: Array.from({ length: top / step + 1 }, (_, index) => index * step) };
  }

  function projection(camera, plane) {
    const centerX = SCENE.width / 2;
    const centerY = SCENE.height / 2 - 4;
    if (plane) {
      return (point) => [
        centerX + (point[plane[0]] - 0.5) * 430,
        centerY - (point[plane[1]] - 0.5) * 225,
        0,
      ];
    }

    const yawCos = Math.cos(camera.yaw);
    const yawSin = Math.sin(camera.yaw);
    const pitchCos = Math.cos(camera.pitch);
    const pitchSin = Math.sin(camera.pitch);
    return (point) => {
      const x = point[0] - 0.5;
      const y = (point[1] - 0.5) * 0.82;
      const z = point[2] - 0.5;
      const horizontal = x * yawCos - z * yawSin;
      const turnedDepth = x * yawSin + z * yawCos;
      const vertical = y * pitchCos - turnedDepth * pitchSin;
      const depth = y * pitchSin + turnedDepth * pitchCos;
      const scale = 900 * camera.zoom / (3.7 - depth);
      return [centerX + horizontal * scale, centerY + 18 - vertical * scale, depth];
    };
  }

  function coverage(available, total, noun) {
    return available === total
      ? `${number(available)} ${noun}`
      : `Showing ${number(available)} of ${number(total)} ${noun}`;
  }

  function renderPointTable(container, points, onSelect) {
    const table = html("table", undefined, "spatial-point-table");
    const header = html("tr");
    for (const name of ["Document", ...AXES.map((axis) => axis.label)]) {
      const cell = html("th", name);
      cell.scope = "col";
      header.append(cell);
    }
    const head = html("thead");
    const body = html("tbody");
    head.append(header);
    table.append(head, body);
    const overflow = html("div", undefined, "spatial-table-scroll");
    overflow.append(table);
    const filter = html("div", undefined, "spatial-table-filter");
    const pager = html("div", undefined, "spatial-pager");
    const status = html("span");
    status.tabIndex = -1;
    status.setAttribute("role", "status");
    let rows = points;
    let page = 0;
    const pageSize = 8;
    const start = () => page * pageSize;
    const previous = button("Previous", "Previous source data page", () => {
      page -= 1;
      render();
      if (previous.disabled) status.focus();
    });
    const next = button("Next", "Next source data page", () => {
      page += 1;
      render();
      if (next.disabled) status.focus();
    });
    const showAll = button("Show all documents", null, () => {
      select(points);
      filter.focus();
    });
    filter.tabIndex = -1;
    pager.append(status, previous, next);
    container.append(filter, overflow, pager);

    function render() {
      body.replaceChildren(...rows.slice(start(), start() + pageSize).map((point) => {
        const row = html("tr");
        const name = html("th");
        name.scope = "row";
        const record = button(point.label, `Inspect document ${point.label}`,
          () => onSelect(point.document_id, "record"));
        record.className = "spatial-record-link";
        name.append(record, html("code", point.document_id.slice(0, 12)));
        row.append(name, ...AXES.map((axis) => html("td", number(point[axis.field]))));
        return row;
      }));
      status.textContent = `${start() + 1}–${Math.min(start() + pageSize, rows.length)} of ${number(rows.length)}`;
      previous.disabled = page === 0;
      next.disabled = start() + pageSize >= rows.length;
      pager.hidden = rows.length <= pageSize;
    }

    function select(selection) {
      rows = selection;
      page = 0;
      filter.replaceChildren();
      if (selection !== points) {
        filter.append(html("p", `${number(selection.length)} documents at the selected coordinates.`), showAll);
      }
      render();
    }

    select(points);
    return select;
  }

  function mountSpace(container, points, total, onSelect, initial) {
    let mode = Object.hasOwn(PLANES, initial?.mode) ? initial.mode : "3D";
    let camera = { ...INITIAL_CAMERA };
    const saved = initial?.camera;
    if ([saved?.yaw, saved?.pitch, saved?.zoom].every(Number.isFinite)) {
      camera = {
        yaw: saved.yaw,
        pitch: clamp(saved.pitch, -1.37, 1.37),
        zoom: clamp(saved.zoom, 0.72, 1.42),
      };
    }
    const snapshot = () => ({ mode, camera: { ...camera } });
    const heading = html("div", undefined, "spatial-heading");
    heading.append(html("h2", "Corpus space"), html("p", coverage(points.length, total, "documents")));
    container.append(heading);
    if (!points.length) {
      container.append(html("p", "The workspace has no retained documents to plot.", "spatial-empty"));
      return { highlight: () => null, destroy: () => {}, snapshot };
    }

    const modeBar = html("div", undefined, "spatial-modes");
    const modeLabel = html("span", "View");
    const modeButtons = new Map();
    const stage = html("div", undefined, "spatial-stage");
    stage.setAttribute("role", "group");
    const canvas = svg("svg", { viewBox: `0 0 ${SCENE.width} ${SCENE.height}`, "aria-hidden": "true" });
    const controls = html("div", undefined, "spatial-controls");
    const cameraControls = html("div", undefined, "spatial-camera");
    const key = html("p", undefined, "spatial-stage-key");
    key.append(html("span", "Document", "spatial-key-document"),
      html("span", "Declares predecessor", "spatial-key-revision"));
    controls.append(cameraControls, key);
    const context = html("p", undefined, "spatial-active-source");
    context.hidden = true;
    stage.append(canvas, controls, context);
    const explanation = html("p", "Axes count retained anchors, declaring inquiry versions, and attributed assessment records. Numbered marks group coincident documents. 3D lines link visible predecessors.", "spatial-note");
    const details = html("details", undefined, "spatial-data");
    const summary = html("summary", "Source data and exact values");
    details.append(summary);
    const showTable = renderPointTable(details, points, onSelect);
    container.append(modeBar, stage, explanation, details);

    const extents = AXES.map((axis) => extent(points, axis.field));
    const normalized = new Map(points.map((point) => [
      point.document_id, AXES.map((axis, index) => point[axis.field] / extents[index].top),
    ]));
    const documentsById = new Map(points.map((point) => [point.document_id, point]));
    let animation = 0;
    let drag;
    let geometry = [];
    let marks = [];
    let previousOrder = [];
    let focusedDocument = null;

    function drawLine(host, start, end, className) {
      const element = svg("line", { class: className });
      host.append(element);
      geometry.push({ element, start, end });
    }

    function drawText(host, point, label, className, offset = [0, 0]) {
      const element = svg("text", { class: className }, label);
      host.append(element);
      geometry.push({ element, start: point, offset });
    }

    function vector(axis, value) {
      const point = [0, 0, 0];
      point[axis] = value;
      return point;
    }

    function grid(host, horizontal, vertical) {
      for (const [along, across] of [[horizontal, vertical], [vertical, horizontal]]) {
        for (const tick of extents[along].ticks) {
          const start = vector(along, tick / extents[along].top);
          const end = [...start];
          end[across] = 1;
          drawLine(host, start, end, "spatial-grid");
        }
      }
    }

    function axis(host, index, horizontal) {
      const end = vector(index, 1);
      drawLine(host, [0, 0, 0], end, "spatial-axis");
      const labels = extents[index].ticks;
      for (const tick of labels.slice(1)) {
        drawText(host, vector(index, tick / extents[index].top), number(tick), "spatial-tick",
          horizontal ? [0, 15] : [-13, 4]);
      }
      drawText(host, end, AXES[index].label, "spatial-axis-label",
        horizontal ? [0, 32] : [-25, -11]);
    }

    function choose(cluster) {
      if (cluster.length === 1) {
        onSelect(cluster[0].document_id, "record");
        return;
      }
      showTable(cluster);
      details.open = true;
      summary.focus();
    }

    function rebuild() {
      geometry = [];
      marks = [];
      previousOrder = [];
      const plane = PLANES[mode];
      const scene = svg("g", {});
      if (plane) grid(scene, ...plane);
      else {
        grid(scene, 0, 2);
        grid(scene, 0, 1);
        grid(scene, 2, 1);
        for (const point of points) {
          if (point.revision_of && normalized.has(point.revision_of)) {
            drawLine(scene, normalized.get(point.revision_of), normalized.get(point.document_id),
              "spatial-lineage-edge");
          }
        }
      }
      for (const [index, horizontal] of plane
        ? [[plane[0], true], [plane[1], false]]
        : [[0, true], [1, false], [2, true]]) axis(scene, index, horizontal);
      drawText(scene, [0, 0, 0], "0", "spatial-tick", [-10, 14]);
      canvas.replaceChildren(scene);
      const clusters = new Map();
      for (const point of points) {
        const coordinates = normalized.get(point.document_id);
        const identity = (plane ? plane.map((index) => coordinates[index]) : coordinates).join(",");
        if (!clusters.has(identity)) clusters.set(identity, []);
        clusters.get(identity).push(point);
      }
      for (const cluster of clusters.values()) {
        const item = svg("g", { class: "spatial-mark" });
        const coordinates = normalized.get(cluster[0].document_id);
        const radius = cluster.length === 1 ? 5.5 : Math.min(13, 8 + String(cluster.length).length);
        const flavor = cluster.some((point) => point.revision_of) ? "spatial-mark-revision" : "spatial-mark-document";
        item.append(svg("circle", { class: "spatial-mark-hit", r: 14 }),
          svg("circle", { class: "spatial-mark-ring", r: radius + 3.5 }),
          svg("circle", { class: flavor, r: radius }));
        if (cluster.length > 1) item.append(svg("text", { class: "spatial-mark-count", y: 3 }, number(cluster.length)));
        const detail = cluster.length > 1
          ? `${number(cluster.length)} documents share these coordinates`
          : cluster[0].label;
        const shownAxes = plane ? plane.map((index) => AXES[index]) : AXES;
        item.append(svg("title", {}, `${detail} · ${shownAxes.map((entry) => `${number(cluster[0][entry.field])} ${entry.label.toLowerCase()}`).join(" · ")}`));
        item.addEventListener("click", () => choose(cluster));
        marks.push({ item, coordinates, cluster });
      }
      highlight(focusedDocument);
      draw();
    }

    function highlight(documentId) {
      focusedDocument = documentId;
      const point = documentsById.get(documentId);
      for (const { item, cluster } of marks) {
        item.classList.toggle("spatial-mark-active", cluster.some((entry) => entry.document_id === documentId));
      }
      context.hidden = !point;
      context.textContent = point ? `Selected event · ${point.label}` : "";
      return point?.label ?? null;
    }

    function draw() {
      const project = projection(camera, PLANES[mode]);
      for (const { element, start, end, offset } of geometry) {
        const [x1, y1] = project(start);
        if (end) {
          const [x2, y2] = project(end);
          attributes(element, { x1, y1, x2, y2 });
        } else {
          attributes(element, { x: x1 + offset[0], y: y1 + offset[1] });
        }
      }
      const ordered = marks.map(({ item, coordinates }) => {
        const [x, y, depth] = project(coordinates);
        item.setAttribute("transform", `translate(${x} ${y})`);
        return { item, depth };
      });
      ordered.sort((left, right) => left.depth - right.depth);
      const nextOrder = ordered.map(({ item }) => item);
      if (nextOrder.some((item, index) => item !== previousOrder[index])) {
        canvas.append(...nextOrder);
        previousOrder = nextOrder;
      }
    }

    function schedule() {
      if (animation) return;
      animation = requestAnimationFrame(() => {
        animation = 0;
        draw();
      });
    }

    function setMode(next) {
      mode = next;
      for (const [name, item] of modeButtons) item.setAttribute("aria-pressed", String(name === mode));
      stage.dataset.view = next;
      const planar = Boolean(PLANES[mode]);
      cameraControls.hidden = planar;
      stage.tabIndex = planar ? -1 : 0;
      stage.setAttribute("aria-label", planar
        ? "Corpus projection. Exact values and links are in the source data table."
        : "Corpus space. Arrow keys rotate, plus or minus zooms, and 0 resets. Exact values and links are in the source data table.");
      rebuild();
    }

    function rotate(yaw, pitch) {
      camera.yaw += yaw;
      camera.pitch = clamp(camera.pitch + pitch, -1.37, 1.37);
      schedule();
    }

    function zoom(delta) {
      camera.zoom = clamp(camera.zoom + delta, 0.72, 1.42);
      schedule();
    }

    function reset() {
      camera = { ...INITIAL_CAMERA };
      schedule();
    }

    const actions = [
      ["←", "Rotate left", () => rotate(-0.21, 0)],
      ["→", "Rotate right", () => rotate(0.21, 0)],
      ["↑", "Tilt up", () => rotate(0, -0.16)],
      ["↓", "Tilt down", () => rotate(0, 0.16)],
      ["+", "Zoom in", () => zoom(0.14)],
      ["−", "Zoom out", () => zoom(-0.14)],
      ["Reset", "Reset 3D camera", reset],
    ];
    cameraControls.append(...actions.map(([label, accessibleName, action]) => button(label, accessibleName, action)));
    stage.addEventListener("keydown", (event) => {
      if (mode !== "3D" || event.target !== stage) return;
      const index = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "+", "-", "0"].indexOf(event.key);
      if (index < 0) return;
      event.preventDefault();
      actions[index][2]();
    });
    canvas.addEventListener("pointerdown", (event) => {
      if (mode !== "3D" || event.button !== 0 || event.target.closest(".spatial-mark")) return;
      drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!drag || event.pointerId !== drag.id) return;
      rotate((event.clientX - drag.x) * 0.012, (event.clientY - drag.y) * 0.012);
      drag.x = event.clientX;
      drag.y = event.clientY;
    });
    canvas.addEventListener("lostpointercapture", () => { drag = undefined; });
    modeBar.append(modeLabel);
    for (const [name, label] of [
      ["3D", "3D perspective"], ["XY", "Anchors and inquiries"], ["XZ", "Anchors and assessments"],
      ["YZ", "Inquiries and assessments"],
    ]) {
      const item = button(name, label, () => setMode(name));
      modeButtons.set(name, item);
      modeBar.append(item);
    }
    setMode(mode);
    return { highlight, snapshot, destroy() { if (animation) cancelAnimationFrame(animation); } };
  }

  function parsedEvents(events) {
    return events.flatMap((event) => {
      const stamp = event.occurred_at;
      const millis = Date.parse(stamp);
      if (!Number.isFinite(millis) || !/(?:Z|[+-]\d{2}:\d{2})$/i.test(stamp)) return [];
      const fraction = (stamp.match(/\.(\d+)(?:Z|[+-]\d{2}:\d{2})$/i)?.[1] ?? "").padEnd(6, "0");
      return [{ ...event, millis, remainder: Number(fraction.slice(3, 6)) }];
    }).sort((left, right) => left.millis - right.millis || left.remainder - right.remainder
      || left.record_id.localeCompare(right.record_id));
  }

  function utc(event) {
    const iso = new Date(event.millis).toISOString();
    const fraction = `${iso.slice(20, 23)}${String(event.remainder).padStart(3, "0")}`
      .replace(/0+$/, "");
    return `${iso.slice(0, 10)} ${iso.slice(11, 19)}${fraction ? `.${fraction}` : ""} UTC`;
  }

  function mountTime(container, points, source, total, onSelect, highlight, initial) {
    const events = parsedEvents(source);
    const byId = new Map(points.map((point) => [point.document_id, point]));
    const revisions = points.filter((point) => point.revision_of);
    const heading = html("div", undefined, "spatial-heading");
    heading.append(html("h2", "Recorded time"), html("p", coverage(events.length, total, "dated events")));
    const modes = html("div", undefined, "spatial-modes");
    const eventPane = html("div", undefined, "spatial-time-pane");
    const revisionPane = html("div", undefined, "spatial-time-pane");
    const eventMode = button("Dated events", null, () => change("dated"));
    const revisionMode = button("Revision links", null, () => change("revisions"));
    modes.append(eventMode, revisionMode);
    container.append(heading, modes, eventPane, revisionPane);

    let timer;
    let play;
    let mode = initial?.mode === "revisions" ? "revisions" : "dated";
    let current = Math.max(0, events.findIndex((event) => event.record_id === initial?.eventId));
    function stop() {
      if (timer) clearInterval(timer);
      timer = undefined;
      if (play) {
        play.textContent = "Play";
        play.setAttribute("aria-label", "Play recorded event sequence");
      }
    }

    function change(next) {
      stop();
      mode = next;
      const dated = mode === "dated";
      eventMode.setAttribute("aria-pressed", String(dated));
      revisionMode.setAttribute("aria-pressed", String(!dated));
      eventPane.hidden = !dated;
      revisionPane.hidden = dated;
      highlight(dated ? events[current]?.document_id : null);
    }

    function mountRevisions() {
      revisionPane.append(html("p", "Each pair is an exact declared predecessor link. This view does not assign calendar dates to revisions.", "spatial-note"));
      if (!revisions.length) {
        revisionPane.append(html("p", "No document in the plotted set declares a predecessor.", "spatial-empty"));
        return;
      }
      const list = html("ol", undefined, "spatial-event-list");
      const pager = html("div", undefined, "spatial-pager");
      const status = html("span");
      status.tabIndex = -1;
      status.setAttribute("role", "status");
      let page = 0;
      const pageSize = 5;
      const previous = button("Previous", "Previous revision links", () => {
        page -= 1;
        render();
        if (previous.disabled) status.focus();
      });
      const next = button("Next", "Next revision links", () => {
        page += 1;
        render();
        if (next.disabled) status.focus();
      });

      function render() {
        const start = page * pageSize;
        list.replaceChildren(...revisions.slice(start, start + pageSize).map((point) => {
          const item = html("li");
          const prior = byId.get(point.revision_of);
          const missing = point.revision_of_retained === false;
          const older = missing
            ? html("code", point.revision_of)
            : button(prior?.label ?? point.revision_of.slice(0, 12),
              `Inspect predecessor ${prior?.label ?? point.revision_of}`,
              () => onSelect(point.revision_of, "record"));
          const newer = button(point.label, `Inspect revision ${point.label}`,
            () => onSelect(point.document_id, "record"));
          if (!missing) older.className = "spatial-record-link";
          newer.className = "spatial-record-link";
          const endpoints = html("div", undefined, "spatial-revision-link");
          endpoints.append(older, html("span", "→"), newer);
          const context = prior ? "Predecessor appears in this plot"
            : missing ? "No retained document has this predecessor ID"
              : "Predecessor is retained outside this plot";
          item.append(endpoints, html("p", context));
          return item;
        }));
        status.textContent = `${start + 1}–${Math.min(start + pageSize, revisions.length)} of ${number(revisions.length)} links`;
        previous.disabled = page === 0;
        next.disabled = start + pageSize >= revisions.length;
      }

      pager.append(status, previous, next);
      pager.hidden = revisions.length <= pageSize;
      revisionPane.append(list, pager);
      render();
    }

    function mountDated() {
      eventPane.append(html("p", "Elapsed time in UTC. Playback steps through recorded events.", "spatial-note"));
      if (!events.length) {
        eventPane.append(html("p", "No dated records are available. Use revision links to follow retained document lineage.", "spatial-empty"));
        return;
      }
      const strip = svg("svg", { viewBox: "0 0 380 44", class: "spatial-time-strip", "aria-hidden": "true" });
      const bins = new Map();
      const first = events[0];
      const last = events.at(-1);
      const sinceStart = (event) => (event.millis - first.millis) * 1000 + event.remainder - first.remainder;
      const domain = sinceStart(last);
      const position = (event) => domain ? 12 + 356 * sinceStart(event) / domain : 190;
      const firstLabel = utc(first);
      const lastLabel = utc(last);
      const sameDay = firstLabel.slice(0, 10) === lastLabel.slice(0, 10);
      const start = html("time", sameDay ? firstLabel.slice(11, -4) : firstLabel.slice(0, 10));
      const end = html("time", sameDay ? lastLabel.slice(11, -4) : lastLabel.slice(0, 10));
      start.dateTime = first.occurred_at;
      end.dateTime = last.occurred_at;
      start.title = firstLabel;
      end.title = lastLabel;
      const endpoints = html("div", undefined, "spatial-time-endpoints");
      endpoints.append(start, end);
      strip.append(svg("line", { x1: 12, x2: 368, y1: 25, y2: 25, class: "spatial-time-axis" }));
      for (const [index, event] of events.entries()) {
        const x = position(event);
        const bin = Math.floor(x / 10);
        if (!bins.has(bin)) bins.set(bin, { index, x, count: 0 });
        bins.get(bin).count += 1;
      }
      for (const { index, x, count } of bins.values()) {
        const dot = svg("circle", { cx: x, cy: 25, r: Math.min(7, 3 + Math.log2(count)), class: "spatial-time-dot" });
        dot.append(svg("title", {}, count === 1 ? utc(events[index]) : `${number(count)} events in this part of the time strip`));
        dot.addEventListener("click", () => { stop(); seek(index); });
        strip.append(dot);
      }
      const cursor = svg("line", { x1: 0, x2: 0, y1: 8, y2: 40, class: "spatial-time-cursor" });
      strip.append(cursor);

      const list = html("ol", undefined, "spatial-event-list spatial-dated-list");
      const listWindow = attributes(html("div", undefined, "spatial-event-window"), {
        role: "region", "aria-label": "Recorded event list",
      });
      const listHint = html("p", "Scroll event list", "spatial-scroll-hint");
      listWindow.append(list);
      listWindow.addEventListener("focusin", stop);
      const transport = html("div", undefined, "spatial-transport");
      const slider = attributes(html("input"), {
        type: "range", min: "0", max: events.length - 1, value: "0", "aria-label": "Recorded event position",
      });
      const previous = button("‹", "Previous recorded event", () => {
        stop();
        seek(current - 1);
        if (previous.disabled) slider.focus();
      });
      const next = button("›", "Next recorded event", () => {
        stop();
        seek(current + 1);
        if (next.disabled) slider.focus();
      });
      play = button("Play", "Play recorded event sequence", () => {
        if (timer) { stop(); return; }
        if (current === events.length - 1) seek(0);
        play.textContent = "Pause";
        play.setAttribute("aria-label", "Pause recorded event sequence");
        timer = setInterval(() => {
          seek(current + 1);
          if (current === events.length - 1) stop();
        }, 850);
      });
      slider.addEventListener("input", () => { stop(); seek(Number(slider.value)); });
      transport.append(previous, play, slider, next);
      transport.hidden = events.length <= 1;
      const caption = html("p", undefined, "spatial-time-caption");
      eventPane.append(strip, endpoints, transport, caption, listHint, listWindow);

      const pageSize = 5;
      let shownPage = -1;
      function seek(index) {
        current = clamp(index, 0, events.length - 1);
        const event = events[current];
        const dateLabel = utc(event);
        slider.value = String(current);
        slider.setAttribute("aria-valuetext", `Event ${number(current + 1)} of ${number(events.length)}, ${dateLabel}`);
        const x = position(event);
        attributes(cursor, { x1: x, x2: x });
        previous.disabled = current === 0;
        next.disabled = current === events.length - 1;
        const sourceLabel = highlight(event.document_id);
        const context = event.document_id
          ? sourceLabel ? `Linked document · ${sourceLabel}` : "Linked document is outside this plot"
          : "No single linked document for this event";
        caption.replaceChildren(
          html("span", `Event ${number(current + 1)} of ${number(events.length)} · ${dateLabel}`),
          html("span", context),
        );
        const page = Math.floor(current / pageSize);
        if (shownPage !== page) {
          shownPage = page;
          list.replaceChildren(...events.slice(page * pageSize, (page + 1) * pageSize).map((entry, row) => {
            const item = html("li");
            const stamp = html("time", utc(entry));
            stamp.dateTime = entry.occurred_at;
            stamp.title = entry.occurred_at;
            const label = button(entry.label, `Inspect ${entry.label}`, () => {
              stop();
              seek(page * pageSize + row);
              onSelect(entry.record_id, "record");
            });
            label.className = "spatial-record-link";
            item.append(stamp, label, html("span", entry.kind.replaceAll("_", " "), "spatial-event-kind"));
            return item;
          }));
          listWindow.scrollTop = 0;
          const scrollable = listWindow.scrollHeight > listWindow.clientHeight;
          listWindow.tabIndex = scrollable ? 0 : -1;
          listHint.hidden = !scrollable;
        }
        for (const [row, item] of [...list.children].entries()) {
          if (row !== current % pageSize) {
            item.removeAttribute("aria-current");
            continue;
          }
          item.setAttribute("aria-current", "true");
          const bottom = item.offsetTop + item.offsetHeight;
          if (item.offsetTop < listWindow.scrollTop) listWindow.scrollTop = item.offsetTop;
          else if (bottom > listWindow.scrollTop + listWindow.clientHeight) {
            listWindow.scrollTop = bottom - listWindow.clientHeight;
          }
        }
      }
      seek(current);
    }

    mountDated();
    mountRevisions();
    change(mode);
    return { stop, snapshot: () => ({ mode, eventId: events[current]?.record_id ?? null }) };
  }

  function mount(container, {
    points, events = [], pointsTotal = points.length, eventsTotal = events.length, onSelect, viewState,
  }) {
    const shell = html("div", undefined, "spatial-layout");
    const space = html("section", undefined, "spatial-panel spatial-space");
    const time = html("section", undefined, "spatial-panel spatial-time");
    space.setAttribute("aria-label", "Corpus space");
    time.setAttribute("aria-label", "Recorded time and document revisions");
    shell.append(space, time);
    container.replaceChildren(shell);
    const plot = mountSpace(space, points, pointsTotal, onSelect, viewState?.space);
    const timeline = mountTime(time, points, events, eventsTotal, onSelect, plot.highlight, viewState?.time);
    return {
      snapshot() {
        return { space: plot.snapshot(), time: timeline.snapshot() };
      },
      destroy() {
        plot.destroy();
        timeline.stop();
        shell.remove();
      },
    };
  }

  window.FolioSpatial = Object.freeze({ mount });
})();
