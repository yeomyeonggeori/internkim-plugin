const pixels = (value) => parseFloat(value) || 0;

function isPlaced(element, page) {
  for (let current = element; current && current !== page; current = current.parentElement) {
    if (["absolute", "fixed"].includes(getComputedStyle(current).position)) return true;
  }
  return false;
}

function reachesPast({ side, outward, boxesOf }, page, parts) {
  const edge = side.toLowerCase();
  const frame = page.getBoundingClientRect();
  const margin = frame[edge] - outward * pixels(getComputedStyle(page)[`padding${side}`]);
  const isOnThePage = (box) => outward * (frame[edge] - box[edge]) > 1;
  const reaches = new Map();
  for (const element of parts) {
    const part = element.closest("table") || element;
    const reach = boxesOf(element).filter(isOnThePage).map((box) => outward * (box[edge] - margin));
    reaches.set(part, Math.max(reaches.get(part) || 0, ...reach));
  }
  return reaches;
}

export function measureMarginOverrun(page, { describe, shownParts, isPainted, ownTextRects }, { tolerance }) {
  const parts = shownParts().filter((element) => !isPlaced(element, page));
  const boxOf = (element) => (isPainted(element) || ownTextRects(element).length ? [element.getBoundingClientRect()] : []);
  const wordBoxes = (element) => (element.matches("td, th") ? [element.getBoundingClientRect()] : ownTextRects(element));
  const margins = [
    { side: "Bottom", outward: 1, boxesOf: boxOf },
    { side: "Right", outward: 1, boxesOf: wordBoxes },
    { side: "Left", outward: -1, boxesOf: wordBoxes },
  ];
  return margins.flatMap((margin) => {
    const past = [...reachesPast(margin, page, parts)].filter(([, reach]) => reach > tolerance);
    const outermost = past.filter(([part]) => !past.some(([other]) => other !== part && other.contains(part)));
    return outermost.map(([part, reach]) => ({ ...describe(part), detail: `reaches ${Math.round(reach)}px into the page's ${margin.side.toLowerCase()} margin` }));
  });
}
