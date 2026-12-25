const sides = ["Top", "Right", "Bottom", "Left"];
const wrappingDisplays = new Set(["flex", "inline-flex", "grid", "inline-grid"]);
const exactFraction = 16;
const layoutRounding = 1;
const inlineBoxDisplays = new Set(["inline-block", "inline-flex", "inline-grid"]);

const pixels = (value) => parseFloat(value) || 0;
const displayOf = (element) => getComputedStyle(element).display;
const isDrawing = (element) => Boolean(element.closest("svg"));
const elementsIn = (page) => Array.from(page.querySelectorAll("*")).filter((element) => !isDrawing(element) && element.localName !== "br");

const isElement = (node) => node.nodeType === Node.ELEMENT_NODE;
const breaksLine = (node) => isElement(node) && (node.localName === "br" || !displayOf(node).startsWith("inline"));

function neighbour(node, direction) {
  let sibling = node[direction];
  while (sibling && sibling.nodeType === 8) sibling = sibling[direction];
  return sibling;
}

function isAtLineEdge(node, direction) {
  const parent = node.parentElement;
  const sibling = neighbour(node, direction);
  if (wrappingDisplays.has(displayOf(parent))) return true;
  if (sibling) return breaksLine(sibling);
  return displayOf(parent) !== "inline" || isAtLineEdge(parent, direction);
}

function trimLineEdges(page) {
  const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
  const nodes = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) nodes.push(node);
  for (const node of nodes) {
    if (!node.textContent.trim() || isDrawing(node.parentElement) || getComputedStyle(node.parentElement).whiteSpace.startsWith("pre")) continue;
    const text = node.textContent.replace(/[ \t\r\n\f]+/g, " ");
    const started = isAtLineEdge(node, "previousSibling") ? text.replace(/^ /, "") : text;
    node.textContent = isAtLineEdge(node, "nextSibling") ? started.replace(/ $/, "") : started;
  }
}

function shareOf(width, whole) {
  return /%$/.test(width) ? (parseFloat(width) / 100) * whole : null;
}

function sizeColumns(page) {
  for (const table of page.querySelectorAll("table")) {
    const whole = table.getBoundingClientRect().width;
    const columns = Array.from(table.querySelectorAll("col")).flatMap((column) => Array(Number(column.getAttribute("span")) || 1).fill(getComputedStyle(column).width));
    const [firstRow] = table.querySelectorAll("tr");
    const cells = Array.from(table.querySelectorAll("td, th"));
    if (columns.length) Array.from(firstRow?.children || []).slice(0, columns.length).forEach((cell, index) => columns[index] !== "auto" && cell.style.setProperty("width", columns[index]));
    table.querySelectorAll("colgroup, col").forEach((column) => column.remove());
    const widths = cells.map((cell) => shareOf(getComputedStyle(cell).width, whole));
    cells.forEach((cell, index) => widths[index] && cell.style.setProperty("width", `${Math.round(widths[index])}px`));
  }
}

const paintsBackground = (style) => style.backgroundImage !== "none" || !/^(transparent|rgba\(0, 0, 0, 0\))$/.test(style.backgroundColor);
const borderOf = (style, side) => ({ width: pixels(style[`border${side}Width`]), line: style[`border${side}Style`], color: style[`border${side}Color`] });
const isDrawn = (border) => border.width > 0 && !/^(none|hidden)$/.test(border.line);
const isBroken = (border) => isDrawn(border) && /^(dashed|dotted)$/.test(border.line);
const borderText = ({ width, line, color }) => `${width}px ${line} ${color}`;

function handBorderDown(owner, side, receiver) {
  const border = borderOf(getComputedStyle(owner), side);
  if (!receiver || !isDrawn(border)) return;
  if (!isDrawn(borderOf(getComputedStyle(receiver), side))) receiver.style.setProperty(`border-${side.toLowerCase()}`, borderText(border));
  owner.style.setProperty(`border-${side.toLowerCase()}`, "0");
}

function settleRowGroups(page) {
  for (const group of page.querySelectorAll("thead, tbody, tfoot")) {
    const style = getComputedStyle(group);
    const rows = Array.from(group.children).filter((child) => child.localName === "tr");
    if (paintsBackground(style)) {
      rows.filter((row) => !paintsBackground(getComputedStyle(row))).forEach((row) => row.style.setProperty("background", style.backgroundImage === "none" ? style.backgroundColor : style.backgroundImage));
      group.style.setProperty("background", "none");
    }
    handBorderDown(group, "Top", rows[0]);
    handBorderDown(group, "Bottom", rows.at(-1));
  }
  for (const row of page.querySelectorAll("tr")) {
    for (const side of ["Top", "Bottom"].filter((name) => isBroken(borderOf(getComputedStyle(row), name)))) {
      const border = borderText(borderOf(getComputedStyle(row), side));
      Array.from(row.children).forEach((cell) => cell.style.setProperty(`border-${side.toLowerCase()}`, border));
      row.style.setProperty(`border-${side.toLowerCase()}`, "0");
    }
  }
}

function brokenLine(side, { width, line, color }, box) {
  const isHorizontal = side === "Top" || side === "Bottom";
  const length = isHorizontal ? box.width : box.height;
  const [across, down] = isHorizontal ? [length, width] : [width, length];
  const middle = width / 2;
  const end = isHorizontal ? `x2="${length}" y1="${middle}" y2="${middle}"` : `y2="${length}" x1="${middle}" x2="${middle}"`;
  const dashes = line === "dashed" ? `stroke-dasharray="${width * 3} ${width * 2}"` : `stroke-dasharray="0 ${width * 2}" stroke-linecap="round"`;
  const strip = document.createElement("span");
  strip.setAttribute("style", `display: block; position: absolute; ${side.toLowerCase()}: -${width}px; ${isHorizontal ? "left" : "top"}: 0; width: ${across}px; height: ${down}px`);
  strip.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="${across}" height="${down}" viewBox="0 0 ${across} ${down}" style="display: block"><line ${end} stroke="${color}" stroke-width="${width}" ${dashes}/></svg>`;
  return strip;
}

function settleFractions(page) {
  for (const element of elementsIn(page)) {
    const style = getComputedStyle(element);
    for (const side of sides) {
      const padding = pixels(style[`padding${side}`]);
      const settled = Math.round(padding * exactFraction) / exactFraction;
      if (settled !== padding) element.style.setProperty(`padding-${side.toLowerCase()}`, `${settled}px`);
    }
  }
}

function drawBrokenLines(page) {
  for (const element of elementsIn(page)) {
    const style = getComputedStyle(element);
    const borders = sides.map((side) => ({ side, border: borderOf(style, side) }));
    const broken = borders.filter(({ border }) => isBroken(border));
    if (!broken.length || new Set(borders.map(({ border }) => borderText(border))).size === 1) continue;
    if (style.position === "static") element.style.setProperty("position", "relative");
    for (const { side, border } of broken) {
      element.style.setProperty(`border-${side.toLowerCase()}`, `${border.width}px solid transparent`);
      element.append(brokenLine(side, border, element.getBoundingClientRect()));
    }
  }
}

const paintsText = (style) => style.webkitBackgroundClip === "text" || style.backgroundClip === "text";

function needsBox(style) {
  const hasBorder = sides.some((side) => pixels(style[`border${side}Width`]) > 0);
  const hasMargin = pixels(style.marginLeft) !== 0 || pixels(style.marginRight) !== 0;
  const isMoved = style.position === "relative" && ["top", "right", "bottom", "left"].some((side) => pixels(style[side]) !== 0);
  return hasBorder || hasMargin || isMoved || (style.backgroundImage !== "none" && !paintsText(style));
}

function boxInlineParts(page) {
  for (const element of elementsIn(page)) {
    const style = getComputedStyle(element);
    if (element.localName !== "img" && style.display === "inline" && needsBox(style) && element.getClientRects().length === 1) element.style.setProperty("display", "inline-block");
  }
}

function spacer(width) {
  const space = document.createElement("span");
  space.setAttribute("style", `display: inline-block; width: ${width}px; height: 1px`);
  return space;
}

function spaceInlineBoxes(page) {
  for (const element of elementsIn(page)) {
    const style = getComputedStyle(element);
    if (!inlineBoxDisplays.has(style.display) && !(element.localName === "img" && style.display === "inline")) continue;
    const [before, after] = [pixels(style.marginLeft), pixels(style.marginRight)];
    if (before > 0) element.before(spacer(before));
    if (after > 0) element.after(spacer(after));
    if (before > 0 || after > 0) element.style.setProperty("margin", `${style.marginTop} 0 ${style.marginBottom}`);
  }
}

function holder(nodes) {
  const box = document.createElement("div");
  nodes[0].before(box);
  box.append(...nodes);
  return box;
}

function holdCellContent(page) {
  for (const cell of page.querySelectorAll("td, th")) if (cell.childNodes.length) holder(Array.from(cell.childNodes));
}

function holdBrokenLines(page) {
  const broken = Array.from(page.querySelectorAll("br")).filter((lineBreak) => wrappingDisplays.has(displayOf(lineBreak.parentElement)));
  for (const parent of new Set(broken.map((lineBreak) => lineBreak.parentElement))) {
    const runs = Array.from(parent.childNodes).reduce((groups, node) => {
      const isLine = node.nodeType === Node.TEXT_NODE || node.localName === "br";
      return isLine ? [...groups.slice(0, -1), [...groups.at(-1), node]] : [...groups, []];
    }, [[]]);
    runs.filter((nodes) => nodes.some((node) => node.textContent.trim())).forEach(holder);
  }
}

const drawingsIn = (page) => Array.from(page.querySelectorAll("svg")).filter((drawing) => !drawing.parentElement.closest("svg"));

function keepDrawingShapes(page) {
  for (const drawing of drawingsIn(page)) {
    const [width, height] = ["width", "height"].map((side) => drawing.getAttribute(side));
    if (!drawing.hasAttribute("viewBox") && pixels(width) && pixels(height)) drawing.setAttribute("viewBox", `0 0 ${pixels(width)} ${pixels(height)}`);
    if (!drawing.hasAttribute("viewBox")) continue;
    const style = getComputedStyle(drawing);
    const isSizedByItsAttributes = style.width === "auto" && style.height === "auto";
    for (const [side, given] of Object.entries({ width, height })) {
      if (given && isSizedByItsAttributes) drawing.style.setProperty(side, /^[\d.]+$/.test(given) ? `${given}px` : given);
    }
    ["width", "height", "preserveAspectRatio"].forEach((name) => drawing.removeAttribute(name));
  }
}

function handFontIntoDrawings(page) {
  for (const drawing of drawingsIn(page).filter((candidate) => candidate.querySelector("text"))) {
    const style = getComputedStyle(drawing.parentElement);
    const inherited = { "font-family": style.fontFamily, "font-size": `${pixels(style.fontSize)}`, "font-weight": style.fontWeight };
    for (const text of drawing.querySelectorAll("text, tspan")) {
      const [fontSize, fontWeight] = [getComputedStyle(text).fontSize, getComputedStyle(text).fontWeight];
      if (fontSize !== style.fontSize) text.setAttribute("font-size", `${pixels(fontSize)}`);
      if (fontWeight !== style.fontWeight) text.setAttribute("font-weight", fontWeight);
    }
    Object.entries(inherited).filter(([name]) => !drawing.hasAttribute(name)).forEach(([name, value]) => drawing.setAttribute(name, value));
  }
}

const limitOf = (value, whole) => shareOf(value, whole) ?? (parseFloat(value) || Infinity);

function roomIn(element) {
  const style = getComputedStyle(element);
  return ["Left", "Right"].reduce((width, side) => width - pixels(style[`padding${side}`]) - pixels(style[`border${side}Width`]), element.getBoundingClientRect().width - layoutRounding);
}

function freeSidesOf(picture) {
  const style = getComputedStyle(picture);
  return { width: style.width === "auto" && !picture.hasAttribute("width"), height: style.height === "auto" && !picture.hasAttribute("height") };
}

function ownWidthOf(picture, free, ratio) {
  const drawn = picture.getBoundingClientRect();
  const isStretched = free.width && displayOf(picture) === "block" && !wrappingDisplays.has(displayOf(picture.parentElement));
  if (!isStretched) return drawn.width;
  return free.height ? picture.naturalWidth : drawn.height * ratio;
}

function sizePictures(page) {
  for (const picture of page.querySelectorAll("img")) {
    const style = getComputedStyle(picture);
    const ratio = picture.naturalWidth / picture.naturalHeight;
    const free = freeSidesOf(picture);
    if (!ratio || !(free.width || free.height)) continue;
    const room = roomIn(picture.parentElement);
    const width = Math.floor(Math.min(ownWidthOf(picture, free, ratio), limitOf(style.maxWidth, room), limitOf(style.maxHeight, room) * ratio));
    const drawn = picture.getBoundingClientRect();
    const isAsDrawn = Math.abs(width - drawn.width) <= 1 && Math.abs(width / ratio - drawn.height) <= 1;
    if (isAsDrawn && !(free.width && free.height)) continue;
    Object.entries({ width: `${width}px`, height: `${width / ratio}px`, "max-width": "none", "max-height": "none" }).forEach(([property, value]) => picture.style.setProperty(property, value));
  }
}

export async function settlePrintLayout(pages, layout) {
  pages.forEach(holdBrokenLines);
  pages.forEach(trimLineEdges);
  pages.forEach(holdCellContent);
  pages.forEach(keepDrawingShapes);
  for (const settle of [sizePictures, settleFractions, settleRowGroups, sizeColumns, boxInlineParts, spaceInlineBoxes, drawBrokenLines, handFontIntoDrawings]) {
    for (const page of pages) {
      await layout.layOut(page);
      settle(page);
    }
  }
}
