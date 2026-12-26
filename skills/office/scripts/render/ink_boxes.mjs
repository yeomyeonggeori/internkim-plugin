const atomicSelector = "img, svg, canvas, video, [data-chart], [data-native-chart]";

const area = (rect) => Math.max(0, rect.right - rect.left) * Math.max(0, rect.bottom - rect.top);

const intersectionArea = (first, second) =>
  area({ left: Math.max(first.left, second.left), top: Math.max(first.top, second.top), right: Math.min(first.right, second.right), bottom: Math.min(first.bottom, second.bottom) });

const roundingError = 1;

const coveredArea = (first, second) => {
  const [across, down] = [Math.min(first.right, second.right) - Math.max(first.left, second.left), Math.min(first.bottom, second.bottom) - Math.max(first.top, second.top)];
  return Math.min(across, down) > roundingError ? across * down : 0;
};

const extentPast = (rect, container) => Math.max(rect.right - container.right, rect.bottom - container.bottom, container.left - rect.left, container.top - rect.top);

const emBand = (rect, emHeight) => {
  const middle = (rect.top + rect.bottom) / 2;
  return rect.bottom - rect.top > emHeight && emHeight > 0 ? { ...rect, top: middle - emHeight / 2, bottom: middle + emHeight / 2 } : rect;
};

const toRect = (rect) => ({ left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom });

const drawingLabelSelector = ".kit-drawing-label, .kit-node, .kit-node *, .kit-mark";

const isDrawingWithItsLabel = (first, second) => (first.localName === "svg" && second.matches(drawingLabelSelector)) || (second.localName === "svg" && first.matches(drawingLabelSelector));

const isWithin = (rect, container, tolerance) => extentPast(rect, container) <= tolerance;

const clips = (style) => [style.overflowX, style.overflowY, style.overflow].some((value) => value && value !== "visible");

export function measureInkBoxes(page, tools, { relation, tolerance, minimumArea, backdropShare, isLayered = false }) {
  const { describe, elementsOf, ownTextRects, isPainted, paintsAbove } = tools;
  const frame = toRect(page.getBoundingClientRect());
  const frameArea = area(frame);

  const textRectsOf = (element) => {
    const emHeight = parseFloat(getComputedStyle(element).fontSize) || 0;
    const bearing = emHeight * (Number(element.closest("[data-kit-bearing]")?.getAttribute("data-kit-bearing")) || 0);
    return ownTextRects(element).map((rect) => emBand({ ...toRect(rect), left: Math.min(rect.left + bearing, rect.right) }, emHeight));
  };

  const boxRectsOf = (element) => {
    const box = toRect(element.getBoundingClientRect());
    const isBox = element.matches(atomicSelector) || (isPainted(element) && !getComputedStyle(element).display.startsWith("inline"));
    return isBox && area(box) > 0 ? [box] : [];
  };

  const parts = elementsOf(page)
    .slice(1)
    .filter((element) => !element.parentElement.closest(atomicSelector))
    .map((element) => ({ element, textRects: textRectsOf(element), rects: [...textRectsOf(element), ...boxRectsOf(element)], box: toRect(element.getBoundingClientRect()) }))
    .filter((part) => part.rects.length > 0);

  const isContainer = (element) => isPainted(element) || clips(getComputedStyle(element));

  const isPlacedFreely = (element, within) => {
    for (let current = element; current && current !== within; current = current.parentElement) {
      if (["absolute", "fixed"].includes(getComputedStyle(current).position)) return true;
    }
    return false;
  };

  const isShape = (element) => {
    if (element.textContent.trim()) return false;
    if (element.localName === "svg") return isPlacedFreely(element, page);
    return !element.matches(atomicSelector) && !element.querySelector(atomicSelector);
  };

  const content = isLayered ? parts.filter((part) => !isShape(part.element)) : parts;

  const isLetOut = (part, holder) => isLayered && !clips(getComputedStyle(holder.element)) && isPlacedFreely(part.element, holder.element);

  const isOverlay = (text, other) =>
    paintsAbove(text.element, other.element) && other.textRects.length === 0 && text.textRects.every((rect) => isWithin(rect, other.box, tolerance) || intersectionArea(rect, other.box) === 0);

  const isTextStruck = (text, other) => text.textRects.some((one) => other.rects.some((rect) => coveredArea(one, rect) >= minimumArea)) && !isOverlay(text, other);

  const isBackdrop = (part) => isPainted(part.element) || part.element.matches(atomicSelector) ? area(part.box) >= frameArea * backdropShare : false;

  const flag = (part, detail) => ({ ...describe(part.element), detail });

  const outermost = (offenders) => offenders.filter((part) => !offenders.some((other) => other !== part && other.element.contains(part.element)));

  const measures = {
    frame: () => {
      const offenders = content.filter((part) => part.rects.some((rect) => extentPast(rect, frame) > tolerance));
      return outermost(offenders).map((part) => flag(part, `${Math.round(Math.max(...part.rects.map((rect) => extentPast(rect, frame))))}px past the page's edge`));
    },

    edge: () => {
      const nearest = (part) => Math.min(...part.textRects.map((rect) => -extentPast(rect, frame)));
      const offenders = content.filter((part) => part.textRects.length > 0 && nearest(part) < tolerance && nearest(part) >= 0);
      return outermost(offenders).map((part) => flag(part, `${Math.round(nearest(part))}px from the edge of the paper`));
    },

    container: () => {
      const containers = elementsOf(page).slice(1).filter(isContainer).map((element) => ({ element, box: toRect(element.getBoundingClientRect()) }));
      const violations = content.flatMap((part) => {
        const holders = containers.filter((holder) => holder.element.contains(part.element) && !isLetOut(part, holder));
        const inkWithin = (holder) => (holder.element === part.element ? part.textRects : part.rects);
        const broken = holders.map((holder) => ({ part, holder, past: Math.max(-Infinity, ...inkWithin(holder).map((rect) => extentPast(rect, holder.box))) })).filter((violation) => violation.past > tolerance);
        return broken.length ? [broken.reduce((innermost, violation) => (innermost.holder.element.contains(violation.holder.element) ? violation : innermost))] : [];
      });
      const reported = outermost(violations.map((violation) => violation.part));
      return violations.filter((violation) => reported.includes(violation.part)).map(({ part, holder, past }) => flag(part, `${Math.round(past)}px past ${describe(holder.element).selector}, which should hold it`));
    },

    sibling: () => {
      const candidates = content.filter((part) => !isBackdrop(part));
      return candidates.flatMap((first, index) =>
        candidates.slice(index + 1).flatMap((second) => {
          if (first.element.contains(second.element) || second.element.contains(first.element) || isDrawingWithItsLabel(first.element, second.element)) return [];
          const covers = isLayered ? isTextStruck(first, second) || isTextStruck(second, first) : first.rects.some((one) => second.rects.some((other) => coveredArea(one, other) >= minimumArea));
          if (!covers) return [];
          const name = describe(second.element);
          return [flag(first, `covers or is covered by ${name.selector}${name.text ? ` "${name.text.slice(0, 24)}"` : ""}`)];
        }),
      );
    },
  };

  return measures[relation]();
}
