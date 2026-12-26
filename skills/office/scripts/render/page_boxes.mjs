const nothingShown = "aside, .kit-foot, .kit-logo, .space-name, .template-place, style, script";
const drawnParts = "table, figure, svg";
const outsideLabel = ".kit-data-label:not(.kit-inside)";

function isMeasurable(element) {
  const style = getComputedStyle(element);
  return style.display !== "none" && style.visibility !== "hidden" && !element.closest(nothingShown);
}

function withinItsLine(rect, lineHeight) {
  const spare = Math.max(0, (rect.height - lineHeight) / 2);
  return { left: rect.left, right: rect.right, top: rect.top + spare, bottom: rect.bottom - spare, height: rect.height - 2 * spare, baseline: rect.baseline };
}

function lineRects(element) {
  const range = document.createRange();
  const lineHeight = parseFloat(getComputedStyle(element).lineHeight) || Infinity;
  return Array.from(element.childNodes)
    .filter((node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim())
    .flatMap((node) => {
      range.selectNodeContents(node);
      return Array.from(range.getClientRects()).filter((rect) => rect.width > 0 && rect.height > 0).map((rect) => withinItsLine(rect, lineHeight));
    });
}

const unbreakableRun = /[^\s\-–—/·,.:()]+/g;
const wholeWord = /\S+/g;
const nameOnAnAxis = ".kit-category";

function standsOnTwoLines(rects) {
  const tops = rects.map((rect) => rect.top);
  return Math.max(...tops) - Math.min(...tops) > Math.min(...rects.map((rect) => rect.height)) / 2;
}

function breaksWord(element) {
  const range = document.createRange();
  const kept = element.matches(nameOnAnAxis) ? wholeWord : unbreakableRun;
  return Array.from(element.childNodes)
    .filter((node) => node.nodeType === Node.TEXT_NODE)
    .some((node) => Array.from(node.textContent.matchAll(kept)).some((match) => {
      range.setStart(node, match.index);
      range.setEnd(node, match.index + match[0].length);
      return standsOnTwoLines(Array.from(range.getClientRects()));
    }));
}

function blockAround(element) {
  let current = element;
  while (current.parentElement && getComputedStyle(current).display.startsWith("inline") && !current.closest("svg")) current = current.parentElement;
  return current;
}

function union(rects) {
  const round = (value) => Math.round(value * 10) / 10;
  return {
    left: round(Math.min(...rects.map((rect) => rect.left))),
    top: round(Math.min(...rects.map((rect) => rect.top))),
    right: round(Math.max(...rects.map((rect) => rect.right))),
    bottom: round(Math.max(...rects.map((rect) => rect.bottom))),
  };
}

function textKind(block) {
  if (block.hasAttribute("data-title")) return "title";
  if (block.closest("td, th")) return "cell";
  return block.matches(outsideLabel) ? "label" : "text";
}

function textBoxes(elements) {
  const writers = new Map();
  elements.forEach((element) => {
    const rects = lineRects(element);
    if (!rects.length) return;
    const block = blockAround(element);
    writers.set(block, [...(writers.get(block) || []), { element, rects }]);
  });
  return Array.from(writers, ([block, written]) => textBox(block, written));
}

function lineCount(rects) {
  const ordered = [...rects].sort((first, second) => first.top - second.top);
  const lines = ordered.reduce(({ count, bottom }, rect) => {
    const isBelow = rect.top >= bottom - rect.height / 2;
    return { count: count + (isBelow ? 1 : 0), bottom: isBelow ? rect.bottom : Math.max(bottom, rect.bottom) };
  }, { count: 0, bottom: -Infinity });
  return lines.count;
}

const holders = ".amount, .item, .first, td, th";

function spillsItsHolder(block, rects) {
  const holder = block.closest(holders);
  if (!holder) return false;
  const inner = holder.getBoundingClientRect().right - (parseFloat(getComputedStyle(holder).paddingRight) || 0);
  return Math.max(...rects.map((rect) => rect.right)) > inner + 2;
}

function leavesItsRow(block, rects) {
  if (!block.matches(".kit-row")) return false;
  const width = Math.max(...rects.map((rect) => rect.right)) - Math.min(...rects.map((rect) => rect.left));
  return width > block.parentElement.getBoundingClientRect().width + 2;
}

function inkedText({ element, rects }) {
  const style = getComputedStyle(element);
  const baselines = rects.map((rect) => rect.baseline);
  return {
    text: Array.from(element.childNodes).filter((node) => node.nodeType === Node.TEXT_NODE).map((node) => node.textContent).join(""),
    family: style.fontFamily.split(",")[0].replace(/["']/g, "").trim(),
    weight: parseInt(style.fontWeight, 10) || 400,
    size: parseFloat(style.fontSize),
    first_baseline: Math.min(...baselines),
    last_baseline: Math.max(...baselines),
  };
}

function textBox(block, written) {
  const rects = written.flatMap((one) => one.rects);
  return {
    kind: textKind(block),
    text: block.textContent.replace(/\s+/g, " ").trim(),
    size: Math.min(...written.map(({ element }) => parseFloat(getComputedStyle(element).fontSize))),
    lines: lineCount(rects),
    spills: spillsItsHolder(block, rects) || leavesItsRow(block, rects),
    breaksWord: standsOnTwoLines(rects) && written.some(({ element }) => breaksWord(element)),
    inked: written.map(inkedText),
    ...union(rects),
  };
}

function ruleBoxes(elements) {
  const ruled = elements.filter((element) => !element.closest("table, svg") && parseFloat(getComputedStyle(element).borderTopWidth) > 0 && !(parseFloat(getComputedStyle(element).borderLeftWidth) > 0));
  return ruled.map((element) => ({ rect: element.getBoundingClientRect(), width: parseFloat(getComputedStyle(element).borderTopWidth) })).map(({ rect, width }) => ({ kind: "rule", ...union([{ left: rect.left, right: rect.right, top: rect.top, bottom: rect.top + width }]) }));
}

function boxesOf(page, selector, kind) {
  return Array.from(page.querySelectorAll(selector)).filter(isMeasurable).map((part) => ({ kind, ...union([part.getBoundingClientRect()]) }));
}

function measuredPage(page) {
  const elements = Array.from(page.querySelectorAll("*")).filter(isMeasurable);
  const items = boxesOf(page, ".item, .drawn, .reading", "item");
  return [...textBoxes(elements), ...ruleBoxes(elements), ...boxesOf(page, drawnParts, "drawn"),  ...boxesOf(page, "tbody tr > :first-child", "row"), ...boxesOf(page, ".kit-bar", "mark"), ...boxesOf(page, ".photo, .space", "photo"), ...items].filter((box) => box.right > box.left && box.bottom > box.top);
}

export function measurePageBoxes(pages) {
  return pages.map(measuredPage);
}
