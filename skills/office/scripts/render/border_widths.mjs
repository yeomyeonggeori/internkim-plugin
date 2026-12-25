const sides = ["top", "right", "bottom", "left"];

// CSS Values and Units 4, "snap a length as a border width": below one pixel becomes one, anything else rounds down.
function snapped(width) {
  return width < 1 ? 1 : Math.floor(width);
}

function snappedDeclarations(style) {
  return sides.flatMap((side) => {
    const width = parseFloat(style.getPropertyValue(`border-${side}-width`)) || 0;
    return Number.isInteger(width) ? [] : [`border-${side}-width: ${snapped(width)}px !important`];
  });
}

export function snapBorderWidths(pages, styles) {
  const elements = pages.flatMap((page) => [page, ...page.querySelectorAll("*")]);
  const plans = elements.map((element) => ({ element, declarations: snappedDeclarations(styles.getComputedStyle(element)) })).filter((plan) => plan.declarations.length);
  for (const { element, declarations } of plans) {
    element.setAttribute("style", [element.getAttribute("style"), ...declarations].filter(Boolean).join("; "));
  }
}
