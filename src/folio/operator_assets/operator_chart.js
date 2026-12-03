const operatorChartPageSize = 8;
const operatorChartSvg = "http://www.w3.org/2000/svg";
let operatorChartResize;

function operatorChartNode(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// Attribute names are fixed by this file; refuse anything that could run code or navigate.
const operatorChartUnsafeAttribute = /^(?:on|href$|xlink:href$|src$|style$)/i;

function operatorChartShape(tag, attributes) {
  const shape = document.createElementNS(operatorChartSvg, tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (operatorChartUnsafeAttribute.test(name)) throw new TypeError(`Refused SVG attribute: ${name}`);
    shape.setAttribute(name, value);
  }
  return shape;
}

function operatorChartPagination(target, page, count, onPage) {
  target.replaceChildren();
  const lastPage = Math.ceil(count / operatorChartPageSize) - 1;
  if (lastPage < 1) return;
  const first = page * operatorChartPageSize + 1;
  const last = Math.min(first + operatorChartPageSize - 1, count);
  const status = operatorChartNode("span", "", `Positions ${first}–${last} of ${count}`);
  status.setAttribute("role", "status");
  target.append(status);
  for (const [label, direction] of [["Previous", -1], ["Next", 1]]) {
    const button = operatorChartNode("button", "secondary", label);
    const nextPage = page + direction;
    button.type = "button";
    button.disabled = nextPage < 0 || nextPage > lastPage;
    button.dataset.chartDirection = String(direction);
    button.setAttribute("aria-label", `${label} assessment positions`);
    button.addEventListener("click", () => {
      onPage(nextPage);
      const controls = Array.from(target.querySelectorAll("button"));
      const enabled = controls.filter(control => !control.disabled);
      (enabled.find(control => control.dataset.chartDirection === String(direction)) ??
        enabled[0])?.focus();
    });
    target.append(button);
  }
}

function renderStateChart({rows, open, page, onPage, stateLabels}) {
  const chart = document.getElementById("state-chart");
  const legend = document.getElementById("state-legend");
  const pagination = document.getElementById("chart-pages");
  operatorChartResize?.disconnect();
  chart.replaceChildren();
  legend.replaceChildren();
  const scale = rows.reduce((largest, row) => Math.max(largest, row.total), 0);
  if (scale === 0) {
    pagination.replaceChildren();
    chart.append(operatorChartNode("p", "notice", "This scope has no selected anchor–position cells."));
    return;
  }
  const statuses = new Set();
  for (const row of rows) {
    for (const [status, count] of row.states) if (count > 0) statuses.add(status);
  }
  const labelEntries = stateLabels instanceof Map ? [...stateLabels] : Object.entries(stateLabels);
  const labels = new Map(labelEntries);
  const stateOrder = [...new Set([...labels.keys(), ...statuses])].filter(key => statuses.has(key));
  const labelFor = state => labels.get(state) ?? state.replaceAll("_", " ");
  for (const state of stateOrder) {
    const item = operatorChartNode("span", "legend-item");
    const swatch = operatorChartNode("span", "swatch");
    swatch.dataset.state = state;
    swatch.setAttribute("aria-hidden", "true");
    item.append(swatch, operatorChartNode("span", "", labelFor(state)));
    legend.append(item);
  }
  const axis = operatorChartNode("div", "chart-axis");
  axis.append(
    operatorChartNode("span", "", "Position"),
    operatorChartNode("span", "", `0 to ${scale} cells`),
    operatorChartNode("span", "", "Total"),
  );
  chart.append(axis);

  const renderedPage = Math.max(0, Math.min(page, Math.ceil(rows.length / operatorChartPageSize) - 1));
  const firstRow = renderedPage * operatorChartPageSize;
  const numericLabels = [];
  for (const row of rows.slice(firstRow, firstRow + operatorChartPageSize)) {
    const line = operatorChartNode("div", "chart-row");
    const title = operatorChartNode("div", "chart-label", row.positionLabel);
    title.append(operatorChartNode("span", "", row.frameLabel));
    const position = `${row.positionLabel}, ${row.frameLabel}`;
    const track = operatorChartShape("svg", {
      class: "chart-track", role: "group", "aria-label": `Assessment states for ${position}`,
    });
    let start = 0;
    const stateCounts = [];
    for (const state of stateOrder) {
      const count = row.states.get(state) ?? 0;
      if (count === 0) continue;
      const caption = `${labelFor(state)}: ${count} of ${row.total} selected cells`;
      stateCounts.push(`${labelFor(state)} ${count}`);
      const rect = operatorChartShape("rect", {
        x: `${100 * start / scale}%`, y: "0", width: `${100 * count / scale}%`, height: "100%",
        tabindex: "0", role: "button", "data-state": state,
        "aria-label": `${position}. ${caption}`, "aria-haspopup": "dialog",
      });
      const tooltip = operatorChartShape("title", {});
      tooltip.textContent = caption;
      rect.append(tooltip);
      const activate = () => open(row, state, rect);
      rect.addEventListener("click", activate);
      rect.addEventListener("keydown", event => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        if (!event.repeat) activate();
      });
      const label = operatorChartShape("text", {
        x: `${100 * (start + count / 2) / scale}%`, y: "50%",
        "dominant-baseline": "middle", "text-anchor": "middle",
        "aria-hidden": "true", "data-state": state,
      });
      label.textContent = String(count);
      numericLabels.push({label, track, fraction: count / scale, minimum: String(count).length * 7 + 8});
      track.append(rect, label);
      start += count;
    }
    line.append(
      title,
      track,
      operatorChartNode("span", "chart-count", String(row.total)),
      operatorChartNode("span", "sr-only", `${position}. ${stateCounts.join(", ")}. Total ${row.total}.`),
    );
    chart.append(line);
  }
  const fitLabels = () => {
    const widths = new Map();
    for (const {track} of numericLabels) {
      if (!widths.has(track)) widths.set(track, track.getBoundingClientRect().width);
    }
    for (const {label, track, fraction, minimum} of numericLabels) {
      label.toggleAttribute("hidden", widths.get(track) * fraction < minimum);
    }
  };
  fitLabels();
  if (typeof ResizeObserver === "function") {
    operatorChartResize = new ResizeObserver(fitLabels);
    operatorChartResize.observe(chart);
  }
  operatorChartPagination(pagination, renderedPage, rows.length, onPage);
}
