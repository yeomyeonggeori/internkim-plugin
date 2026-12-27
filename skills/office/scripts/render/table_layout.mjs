import { resolveLength } from "./css_values.mjs";

const layoutRounding = 1;
const freeOfItsPlace = { "min-width": "0", "max-width": "none", flex: "none" };

const sum = (numbers) => numbers.reduce((total, number) => total + number, 0);
const spanOf = (element, direction) => Number(element.getAttribute(direction)) || 1;

export const tableRows = (table) => Array.from(table.querySelectorAll("tr")).filter((row) => row.closest("table") === table);

function placedCells(table) {
  const placed = [];
  let coveredFromAbove = [];
  for (const row of tableRows(table)) {
    const coveredBelow = coveredFromAbove.map((rows) => rows - 1);
    let end = 0;
    for (const cell of row.children) {
      let start = end;
      while (coveredFromAbove[start] > 0) start += 1;
      end = start + spanOf(cell, "colspan");
      for (let column = start; column < end; column += 1) coveredBelow[column] = spanOf(cell, "rowspan") - 1;
      placed.push({ cell, start, end });
    }
    coveredFromAbove = coveredBelow;
  }
  return placed;
}

function columnsBetween(edges, placed, table) {
  const declared = Array.from(table.querySelectorAll("col")).flatMap((column) => Array(spanOf(column, "span")).fill(column));
  return edges.slice(1).map((end, index) => {
    const start = edges[index];
    const cells = placed.filter((one) => one.start === start && one.end === end).map(({ cell }) => cell);
    const written = [declared[start], ...cells].filter(Boolean).map((element) => getComputedStyle(element).width);
    return { start, end, cells, written: written.find((width) => width !== "auto") || "auto" };
  });
}

function readTable(table) {
  const placed = placedCells(table);
  const edges = [...new Set(placed.flatMap(({ start, end }) => [start, end]))].sort((first, second) => first - second);
  return { table, placed, columns: columnsBetween(edges, placed, table), isEven: getComputedStyle(table).tableLayout === "fixed" };
}

function lengthsWritten(columns, whole) {
  return columns.map(({ written }) => resolveLength(written, { percentBase: whole })).map((length) => (Number.isFinite(length) ? length : null));
}

function takeWidthsOff({ table, placed }) {
  table.querySelectorAll("colgroup, col").forEach((column) => column.remove());
  placed.forEach(({ cell }) => cell.style.setProperty("width", "auto"));
}

function drawnWidths({ placed, columns }) {
  const boxAt = (side, edge) => placed.find((one) => one[side] === edge)?.cell.getBoundingClientRect();
  const leftAt = (edge) => boxAt("start", edge)?.left ?? boxAt("end", edge).right;
  const rightAt = (edge) => boxAt("end", edge)?.right ?? boxAt("start", edge).left;
  return columns.map(({ start, end }) => rightAt(end) - leftAt(start));
}

async function widthsAt(tableWidth, tables, page, layout) {
  const styles = tables.map(({ table }) => table.getAttribute("style") || "");
  for (const { table } of tables) Object.entries({ width: tableWidth, ...freeOfItsPlace }).forEach(([property, value]) => table.style.setProperty(property, value));
  await layout.layOut(page);
  const widths = tables.map(drawnWidths);
  tables.forEach(({ table }, index) => table.setAttribute("style", styles[index]));
  return widths;
}

function sharedOut(room, gaps) {
  const smallestFirst = [...gaps.keys()].sort((first, second) => gaps[first] - gaps[second]);
  const shares = gaps.map(() => 0);
  let [left, weight] = [Math.max(room, 0), sum(gaps.map(Math.sqrt))];
  for (const index of smallestFirst.filter((candidate) => gaps[candidate] > 0)) {
    const own = Math.sqrt(gaps[index]);
    shares[index] = Math.min(gaps[index], (left * own) / weight);
    left -= shares[index];
    weight -= own;
  }
  return shares;
}

function grownToward(goals, widths, whole) {
  const shares = sharedOut(whole - sum(widths), goals.map((goal, index) => Math.max(goal - widths[index], 0)));
  return widths.map((width, index) => width + shares[index]);
}

function stretched(widths, isOpen, natural, whole) {
  const weights = natural.map((width, index) => (isOpen[index] ? width : 0));
  const spare = Math.max(whole - sum(widths), 0);
  return widths.map((width, index) => width + (spare * weights[index]) / sum(weights));
}

function columnWidths({ least, natural, asked, whole }) {
  const wanted = natural.map((width, index) => asked[index] ?? width);
  const widths = grownToward(wanted, grownToward(natural, least, whole), whole);
  return stretched(widths, asked.map((width) => width === null || !asked.includes(null)), natural, whole);
}

function settledWidths({ columns, isEven }, whole, least, natural) {
  const asked = lengthsWritten(columns, whole);
  const alike = columns.map(() => 1);
  if (isEven) return columnWidths({ least: alike, natural: alike, asked, whole });
  return columnWidths({ least, natural: natural.map((width) => width + layoutRounding), asked, whole });
}

export function settleRows(page) {
  for (const row of Array.from(page.querySelectorAll("table")).flatMap(tableRows)) {
    for (const cell of row.children) {
      const written = [cell, row].map((element) => resolveLength(getComputedStyle(element).height, {})).filter(Number.isFinite);
      cell.style.setProperty("height", "auto");
      if (written.length) cell.style.setProperty("min-height", `${Math.max(...written)}px`);
    }
  }
}

export async function settleColumns(page, layout) {
  const tables = Array.from(page.querySelectorAll("table"), readTable).filter(({ columns }) => columns.length);
  if (!tables.length) return;
  tables.forEach(takeWidthsOff);
  await layout.layOut(page);
  const wholes = tables.map((table) => sum(drawnWidths(table)));
  const least = await widthsAt("min-content", tables, page, layout);
  const natural = await widthsAt("max-content", tables, page, layout);
  tables.forEach((table, index) => {
    const widths = settledWidths(table, wholes[index], least[index], natural[index]);
    table.columns.forEach(({ cells }, column) => cells.forEach((cell) => cell.style.setProperty("width", `${widths[column]}px`)));
  });
}
