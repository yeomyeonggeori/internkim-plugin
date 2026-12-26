const characterWidthShare = 0.5;
const characterHeightShare = 0.7;
const anchorOffsets = { start: 0, middle: -0.5, end: -1 };
const centeredBaselines = new Set(["middle", "central"]);

export function drawingOf(element) {
  const drawing = element.closest("svg");
  return drawing?.parentElement?.closest("svg") ? drawingOf(drawing.parentElement) : drawing;
}

function fitOf(drawing) {
  const [left, top, across, down] = (drawing?.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
  if (!(across > 0 && down > 0)) return null;
  const box = drawing.getBoundingClientRect();
  const scale = Math.min(box.width / across, box.height / down);
  return { scale, left: box.left + (box.width - across * scale) / 2 - left * scale, top: box.top + (box.height - down * scale) / 2 - top * scale };
}

function writtenSize(label) {
  return parseFloat(label.closest("[font-size]")?.getAttribute("font-size")) || parseFloat(getComputedStyle(label).fontSize);
}

export function labelSize(label) {
  return writtenSize(label) * (fitOf(drawingOf(label))?.scale ?? 1);
}

export function characterAtTheAnchor(label) {
  const fit = fitOf(drawingOf(label));
  const [x, y] = ["x", "y"].map((name) => parseFloat(label.getAttribute(name)));
  if (!fit || label.closest("[transform]") || !Number.isFinite(x) || !Number.isFinite(y)) return null;
  const size = writtenSize(label) * fit.scale;
  const [width, height] = [size * characterWidthShare, size * characterHeightShare];
  const anchor = label.closest("[text-anchor]")?.getAttribute("text-anchor");
  const left = fit.left + x * fit.scale + width * (anchorOffsets[anchor] ?? 0);
  const isCentered = centeredBaselines.has(label.closest("[dominant-baseline]")?.getAttribute("dominant-baseline"));
  const bottom = fit.top + y * fit.scale + (isCentered ? height / 2 : 0);
  return { left, right: left + width, top: bottom - height, bottom, width, height };
}
