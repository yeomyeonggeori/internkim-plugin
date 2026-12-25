export function parseColor(text) {
  const value = String(text).trim();
  const hex = /^#([0-9a-fA-F]{3,8})$/.exec(value);
  if (hex) {
    const digits = hex[1].length <= 4 ? hex[1].split("").map((digit) => digit + digit).join("") : hex[1];
    const channels = digits.match(/../g).map((pair) => parseInt(pair, 16));
    return { red: channels[0], green: channels[1], blue: channels[2], alpha: channels.length > 3 ? channels[3] / 255 : 1 };
  }
  const functional = /^rgba?\(([^)]*)\)$/.exec(value);
  if (!functional) return null;
  const [red, green, blue, alpha = 1] = functional[1].split(/[\s,/]+/).filter(Boolean).map((part) => (part.endsWith("%") ? parseFloat(part) / 100 : parseFloat(part)));
  return { red, green, blue, alpha };
}

const hexOf = (color) => `#${["red", "green", "blue"].map((channel) => Math.round(color[channel]).toString(16).padStart(2, "0")).join("").toUpperCase()}`;

const isVisibleColor = (color) => Boolean(color) && color.alpha > 0;

const pixels = (value) => parseFloat(value) || 0;

const sides = ["Top", "Right", "Bottom", "Left"];

const tableParts = new Set(["TABLE", "THEAD", "TBODY", "TFOOT", "TR", "TD", "TH", "CAPTION", "COLGROUP", "COL"]);

import { measureInkBoxes } from "./ink_boxes.mjs";
import { measureBrokenWords, measureLineRunts, notesSelector } from "./inline_text.mjs";
import { nativeChartOf } from "./native_charts.mjs";

const frameSelector = ".kit-foot";

const sameColor = (first, second) => ["red", "green", "blue"].every((channel) => Math.abs(first[channel] - second[channel]) < 2);

const borderWidths = (style) => sides.map((side) => (style[`border${side}Style`] === "none" ? 0 : pixels(style[`border${side}Width`])));

const hasFullBorder = (style) => borderWidths(style).every((width) => width >= 0.5);

const areaOf = (rect) => Math.max(0, rect.width) * Math.max(0, rect.height);

function boxReader(page, tools) {
  const { descendantTextRects } = tools;
  const styleOf = (element) => getComputedStyle(element);
  const rectOf = (element) => element.getBoundingClientRect();
  const backgroundOf = (element) => parseColor(styleOf(element).backgroundColor);

  const groundBehind = (element) => {
    for (let current = element.parentElement; current; current = current.parentElement) {
      const color = backgroundOf(current);
      if (isVisibleColor(color)) return color;
    }
    return { red: 255, green: 255, blue: 255, alpha: 1 };
  };

  const isFilled = (element) => {
    const fill = backgroundOf(element);
    return isVisibleColor(fill) && !sameColor(fill, groundBehind(element));
  };

  const isPainted = (element) => {
    const style = styleOf(element);
    return isFilled(element) || (style.backgroundImage && style.backgroundImage !== "none") || borderWidths(style).some((width) => width >= 0.5);
  };

  const readsAsBox = (element) => {
    const style = styleOf(element);
    return isFilled(element) || (style.backgroundImage && style.backgroundImage !== "none") || hasFullBorder(style);
  };

  const isCard = (element) => {
    if (element === page || tableParts.has(element.tagName.toUpperCase()) || element.closest("svg, figure, table")) return false;
    const style = styleOf(element);
    if (style.display.startsWith("inline")) return false;
    const rect = rectOf(element);
    if (rect.width < 60 || rect.height < 40 || descendantTextRects(element).length === 0) return false;
    return isFilled(element) || hasFullBorder(style);
  };

  const shownParts = () => tools.elementsOf(page).slice(1).filter((element) => !element.closest(`${notesSelector}, ${frameSelector}`));

  return { styleOf, rectOf, backgroundOf, isPainted, readsAsBox, isCard, shownParts };
}

export function measureDesignRules(page, rules, tools) {
  const { describe, elementsOf, ownTextRects, descendantTextRects, slideSize, backgroundShareOfSlide, paintsAbove } = tools;
  const { styleOf, rectOf, backgroundOf, isPainted, readsAsBox, isCard, shownParts } = boxReader(page, tools);
  const finding = (element, detail) => ({ ...describe(element), detail });
  const fontSize = (element) => pixels(styleOf(element).fontSize);
  const textElements = () => elementsOf(page).filter((element) => ownTextRects(element).length > 0);

  const largestRadius = (element) => {
    const style = styleOf(element);
    const rect = rectOf(element);
    return Math.max(...["TopLeft", "TopRight", "BottomRight", "BottomLeft"].map((corner) => {
      const value = String(style[`border${corner}Radius`] || "0").split(/\s+/)[0];
      return value.endsWith("%") ? (parseFloat(value) / 100) * Math.min(rect.width, rect.height) : pixels(value);
    }));
  };

  const drawnBoxes = (isBox = isPainted) => {
    const pageArea = areaOf(rectOf(page));
    return shownParts()
      .filter((element) => element.matches("img, svg, canvas, video, figure, table") || (isBox(element) && areaOf(rectOf(element)) < pageArea * backgroundShareOfSlide))
      .map(rectOf)
      .filter((rect) => rect.width > 0 && rect.height > 0);
  };

  const isRule = (rect, ruleMaximum) => Math.min(rect.width, rect.height) <= ruleMaximum;

  const fillingBoxes = (ruleMaximum) => drawnBoxes(readsAsBox).filter((rect) => !isRule(rect, ruleMaximum));

  const fillingRects = (ruleMaximum) => [...shownParts().flatMap((element) => ownTextRects(element)), ...fillingBoxes(ruleMaximum)];

  const contentRects = (container) => [
    ...descendantTextRects(container),
    ...Array.from(container.querySelectorAll("img, svg, canvas, video, figure, table")).map(rectOf),
  ].filter((rect) => rect.width > 0 && rect.height > 0);

  const innerBox = (element) => {
    const style = styleOf(element);
    const rect = rectOf(element);
    const top = rect.top + pixels(style.borderTopWidth) + pixels(style.paddingTop);
    const bottom = rect.bottom - pixels(style.borderBottomWidth) - pixels(style.paddingBottom);
    return { top, height: Math.max(0, bottom - top) };
  };

  const spansWithin = (rects, frame) =>
    rects
      .map((rect) => ({ top: Math.max(0, rect.top - frame.top), bottom: Math.min(frame.height, rect.bottom - frame.top) }))
      .filter((span) => span.bottom > span.top)
      .sort((first, second) => first.top - second.top);

  const emptyGaps = (rects, frame) => {
    const gaps = [];
    let reached = 0;
    for (const span of [...spansWithin(rects, frame), { top: frame.height, bottom: frame.height }]) {
      if (span.top > reached) gaps.push(span.top - reached);
      reached = Math.max(reached, span.bottom);
    }
    return gaps;
  };

  const widestEmptyBand = (rects, frame) => {
    const spans = spansWithin(rects, frame);
    if (spans.length === 0) return null;
    let reached = spans[0].top;
    let widest = { top: reached, bottom: reached };
    for (const span of [...spans, { top: frame.height, bottom: frame.height }]) {
      if (span.top - reached > widest.bottom - widest.top) widest = { top: reached, bottom: span.top };
      reached = Math.max(reached, span.bottom);
    }
    return widest;
  };

  const innerBottomOf = (element) => {
    const style = styleOf(element);
    return rectOf(element).bottom - pixels(style.borderBottomWidth) - pixels(style.paddingBottom);
  };

  const setHeightOf = (element) => (/px$/.test(styleOf(element).height) ? pixels(styleOf(element).height) : null);

  const boxBoundingTheContent = (contentEnd, frame) =>
    shownParts().find((element) => setHeightOf(element) !== null && Math.abs(innerBottomOf(element) - frame.top - contentEnd) <= 2 && rectOf(element).bottom - frame.top < frame.height - 2);

  const describeBoundingBox = (box, frame) =>
    `; it all sits in ${describe(box).selector}, whose height is set to ${Math.round(setHeightOf(box))}px, so its content ends at ${Math.round(innerBottomOf(box) - frame.top)}px and nothing inside it reaches lower until that box is taller`;

  const paintedColors = (element) => {
    const style = styleOf(element);
    const borders = sides.filter((side, index) => borderWidths(style)[index] > 0).map((side) => style[`border${side}Color`]);
    const drawn = element.closest("svg") ? ["fill", "stroke", "stop-color"].map((name) => element.getAttribute(name) || "") : [];
    const text = ownTextRects(element).length > 0 ? [style.color] : [];
    return [...text, style.backgroundColor, ...borders, ...drawn].map(parseColor).filter(Boolean);
  };

  const measures = {
    canvasFill: ({ tolerance }) => {
      const rect = rectOf(page);
      const isWrong = Math.abs(rect.width - slideSize.width) > tolerance || Math.abs(rect.height - slideSize.height) > tolerance;
      return isWrong ? [finding(page, `drawn ${Math.round(rect.width)}x${Math.round(rect.height)}px on a ${slideSize.width}x${slideSize.height}px canvas`)] : [];
    },

    oneSidedAccentBar: ({ minimumWidth, ratio, stripMaximum, stripShareOfEdge }) => {
      const bordered = elementsOf(page).slice(1).flatMap((element) => {
        const style = styleOf(element);
        const widths = borderWidths(style);
        const widest = Math.max(...widths);
        const side = widths.indexOf(widest);
        if (widest < minimumWidth || widths.some((width, index) => index !== side && width * ratio > widest)) return [];
        const isSideRule = (side === 1 || side === 3) && descendantTextRects(element).length > 0;
        const isBox = isSideRule || isVisibleColor(backgroundOf(element)) || largestRadius(element) > 0 || widths.some((width, index) => index !== side && width > 0);
        return isBox ? [finding(element, `a ${widest}px ${sides[side].toLowerCase()} border`)] : [];
      });
      const strips = elementsOf(page).slice(1).flatMap((element) => {
        const host = element.parentElement;
        if (!host || host === page || !isCard(host) || descendantTextRects(element).length > 0 || !isVisibleColor(backgroundOf(element))) return [];
        const rect = rectOf(element);
        const hostRect = rectOf(host);
        const isSideStrip = rect.width <= stripMaximum && rect.height >= hostRect.height * stripShareOfEdge && (Math.abs(rect.left - hostRect.left) <= 2 || Math.abs(rect.right - hostRect.right) <= 2);
        const isEdgeBar = rect.height <= stripMaximum && rect.width >= hostRect.width * stripShareOfEdge && (Math.abs(rect.top - hostRect.top) <= 2 || Math.abs(rect.bottom - hostRect.bottom) <= 2);
        return isSideStrip || isEdgeBar ? [finding(host, `a ${Math.round(Math.min(rect.width, rect.height))}px strip along one edge`)] : [];
      });
      return [...bordered, ...strips];
    },

    brokenWord: (threshold) => measureBrokenWords(page, { describe, elementsOf }, threshold),

    chartCollapsed: ({ minimumHeight, minimumWidth }) =>
      Array.from(page.querySelectorAll("figure[data-chart]")).flatMap((figure) => {
        const box = rectOf(nativeChartOf(figure));
        return box.height < minimumHeight || box.width < minimumWidth ? [finding(figure, `a chart drawn ${Math.round(box.width)}x${Math.round(box.height)}px, too small to show its marks`)] : [];
      }),

    footReached: ({ maximumEmptyShare, maximumBandShare, ruleMaximum, pageTypes }) => {
      if (!pageTypes.includes(page.dataset.type || "")) return [];
      const frame = rectOf(page);
      const spans = spansWithin(fillingRects(ruleMaximum), frame);
      if (spans.length === 0) return [];
      const lowest = Math.max(...spans.map((span) => span.bottom));
      const band = widestEmptyBand(fillingRects(ruleMaximum), frame);
      if (band.bottom < lowest && band.bottom - band.top > frame.height * maximumBandShare) return [finding(page, `nothing is drawn between ${Math.round(band.top)}px and ${Math.round(band.bottom)}px of the ${Math.round(frame.height)}px page`)];
      if (frame.height - lowest <= frame.height * maximumEmptyShare) return [];
      const box = boxBoundingTheContent(lowest, frame);
      return [finding(page, `everything drawn ends ${Math.round(lowest)}px down the ${Math.round(frame.height)}px page${box ? describeBoundingBox(box, frame) : ""}`)];
    },

    widthReached: ({ minimumShare, ruleMaximum, pageTypes }) => {
      if (!pageTypes.includes(page.dataset.type || "")) return [];
      const frame = rectOf(page);
      const [left, right] = [frame.left + pixels(styleOf(page).paddingLeft), frame.right - pixels(styleOf(page).paddingRight)];
      const isFrame = (element) => element.closest("[data-title], .kit-logo");
      const rects = [...shownParts().filter((element) => !isFrame(element)).flatMap((element) => ownTextRects(element)), ...fillingBoxes(ruleMaximum)];
      const reached = (Math.max(...rects.map((rect) => rect.right)) - left) / (right - left);
      return rects.length && reached < minimumShare ? [finding(page, `what stands under the title ends ${Math.round(reached * 100)}% of the way across`)] : [];
    },

    centredText: ({ minimumInset, tolerance }) => {
      const isSetByItsHost = (element) => element.closest("table, svg, [data-native-chart], .kit-drawing-label, .kit-node, .kit-mark, .kit-foot");
      const inside = (element) => {
        const [box, style] = [rectOf(element), styleOf(element)];
        return { left: box.left + pixels(style.paddingLeft), right: box.right - pixels(style.paddingRight) };
      };
      return textElements().filter((element) => !isSetByItsHost(element)).flatMap((element) => {
        const rects = ownTextRects(element);
        const ink = { left: Math.min(...rects.map((rect) => rect.left)), right: Math.max(...rects.map((rect) => rect.right)), top: Math.min(...rects.map((rect) => rect.top)), bottom: Math.max(...rects.map((rect) => rect.bottom)) };
        let holder = element;
        while (holder !== page && inside(holder).right - inside(holder).left - (ink.right - ink.left) <= 2 * minimumInset) holder = holder.parentElement;
        const [before, after] = [ink.left - inside(holder).left, inside(holder).right - ink.right];
        const standsAlone = !contentRects(holder).some((rect) => rect.top < ink.bottom && rect.bottom > ink.top && (rect.right <= ink.left || rect.left >= ink.right));
        return standsAlone && before > minimumInset && Math.abs(before - after) <= tolerance ? [finding(element, "stands centred in its part")] : [];
      });
    },

    insideMargins: ({ tolerance }) => {
      const frame = rectOf(page);
      const style = styleOf(page);
      const [right, bottom] = [frame.right - pixels(style.paddingRight), frame.bottom - pixels(style.paddingBottom)];
      const isPlacedApart = (element) => {
        for (let current = element; current && current !== page; current = current.parentElement) if (styleOf(current).position === "absolute" && !current.closest("[data-native-chart]")) return true;
        return false;
      };
      return elementsOf(page).filter((element) => !element.closest(`.kit-foot, .kit-logo, ${notesSelector}`) && !isPlacedApart(element)).flatMap((element) => {
        const rects = ownTextRects(element);
        if (!rects.length) return [];
        const lineHeight = pixels(styleOf(element).lineHeight) || Infinity;
        const footOf = (rect) => rect.bottom - Math.max(0, rect.height - lineHeight) / 2;
        const [beyond, below] = [Math.max(...rects.map((rect) => rect.right)) - right, Math.max(...rects.map(footOf)) - bottom];
        const crossed = [beyond > tolerance ? `${Math.round(beyond)}px past the right margin` : "", below > tolerance ? `${Math.round(below)}px below the foot line` : ""].filter(Boolean);
        return crossed.length ? [finding(element, crossed.join(" and "))] : [];
      });
    },

    lookSizes: ({ allowed, tolerance }) => {
      const isSetByItsHost = (element) => element.closest("svg, [data-native-chart], sup, sub, .unit, .qualifier, [data-kit-fitted]");
      const nearest = (size) => Object.entries(allowed).sort((first, second) => Math.abs(first[1] - size) - Math.abs(second[1] - size))[0];
      return textElements().filter((element) => !isSetByItsHost(element)).flatMap((element) => {
        const [name, size] = nearest(fontSize(element));
        return Math.abs(size - fontSize(element)) > tolerance ? [finding(element, `${Math.round(fontSize(element) * 10) / 10}px; the nearest style is ${name}, ${size}px`)] : [];
      });
    },

    lookColors: ({ allowed, tolerance }) => {
      const known = allowed.map((color) => parseColor(`#${color}`));
      const isKnown = (color) => known.some((one) => ["red", "green", "blue"].every((channel) => Math.abs(one[channel] - color[channel]) <= tolerance));
      return elementsOf(page).filter((element) => !element.closest(`[data-native-chart], .kit-logo, ${notesSelector}`)).flatMap((element) => {
        const outside = paintedColors(element).filter((color) => isVisibleColor(color) && !isKnown(color));
        return outside.length ? [finding(element, `painted ${[...new Set(outside.map(hexOf))].join(", ")}`)] : [];
      });
    },

    lookFamilies: ({ allowed }) => {
      const known = new Set(allowed.map((name) => name.toLowerCase()));
      return textElements().flatMap((element) => {
        const family = styleOf(element).fontFamily.split(",")[0].trim().replace(/^["']|["']$/g, "");
        return known.has(family.toLowerCase()) ? [] : [finding(element, `set in ${family}`)];
      });
    },

    cardFill: ({ maximumEmptyShare, minimumEmptyHeight, minimumGap, pageTypes }) => {
      if (!pageTypes.includes(page.dataset.type || "")) return [];
      const pageArea = areaOf(rectOf(page));
      return shownParts()
        .filter((element) => isCard(element) && !styleOf(element).backgroundImage.includes("url(") && areaOf(rectOf(element)) < pageArea * backgroundShareOfSlide)
        .flatMap((card) => {
          const inner = innerBox(card);
          if (inner.height <= 0) return [];
          const gaps = emptyGaps(contentRects(card), inner).filter((gap) => gap >= minimumGap);
          const empty = gaps.reduce((sum, gap) => sum + gap, 0);
          if (empty < minimumEmptyHeight || empty <= inner.height * maximumEmptyShare) return [];
          return [finding(card, `nothing is drawn across ${Math.round(empty)}px (${Math.round((empty / inner.height) * 100)}%) of its ${Math.round(inner.height)}px inner height, in gaps of ${gaps.map((gap) => `${Math.round(gap)}px`).join(", ")} above, between and below what it holds`)];
        });
    },

    inkBoxes: (threshold) => measureInkBoxes(page, { describe, elementsOf, ownTextRects, isPainted, paintsAbove }, threshold),

    emptyPaint: ({ minimumArea }) => {
      const holdsSomething = (element) => descendantTextRects(element).length > 0 || Boolean(element.querySelector("img, svg, canvas, video, table, figure")) || element.matches("img, svg, canvas, video, hr, td, th, col, input");
      const isWriteInLine = (element) => !isVisibleColor(backgroundOf(element)) && borderWidths(styleOf(element)).filter((width) => width >= 0.5).length === 1;
      const paintsNothing = (style) => !isVisibleColor(parseColor(style.backgroundColor)) && (!style.backgroundImage || style.backgroundImage === "none") && !borderWidths(style).some((width) => width >= 0.5);
      const emptyBoxes = shownParts().filter((element) => !element.closest("svg, figure[data-chart], table") && isPainted(element) && !holdsSomething(element) && !isWriteInLine(element) && areaOf(rectOf(element)) >= minimumArea);
      const ornaments = shownParts().flatMap((element) => ["::before", "::after"].filter((side) => {
        const style = getComputedStyle(element, side);
        return /^["']\s*["']$/.test(style.content || "") && style.display !== "none" && !paintsNothing(style);
      }).map((side) => finding(element, `its ${side} is painted and holds no word`)));
      return [...emptyBoxes.map((element) => finding(element, "painted, with nothing in it")), ...ornaments];
    },

    marginOverrun: ({ tolerance }) => {
      const frame = rectOf(page);
      const foot = frame.bottom - pixels(styleOf(page).paddingBottom);
      const isPlaced = (element) => {
        for (let current = element; current && current !== page; current = current.parentElement) if (["absolute", "fixed"].includes(styleOf(current).position)) return true;
        return false;
      };
      const over = shownParts().filter((element) => (isPainted(element) || ownTextRects(element).length > 0) && !isPlaced(element) && rectOf(element).bottom > foot + tolerance && rectOf(element).bottom < frame.bottom - 1);
      const outermost = over.filter((element) => !over.some((other) => other !== element && other.contains(element)));
      return outermost.map((element) => finding(element, `ends ${Math.round(rectOf(element).bottom - foot)}px inside the page's bottom margin`));
    },

    sharedColumns: ({ minimumRows, tolerance }) => {
      const columnsOf = (row) => {
        const cells = Array.from(row.children).filter((cell) => !cell.closest("aside") && styleOf(cell).position !== "absolute").map(rectOf).filter((rect) => rect.width > 0 && rect.height > 0).sort((first, second) => first.left - second.left);
        const isAcross = cells.length > 1 && cells.every((cell, index) => index === 0 || cell.left >= cells[index - 1].right - tolerance);
        return isAcross && Math.max(...cells.map((cell) => cell.top)) < Math.min(...cells.map((cell) => cell.bottom)) ? cells.map((cell) => cell.left) : null;
      };
      return shownParts().filter((list) => !list.closest("table, svg, figure") && list.children.length >= minimumRows).flatMap((list) => {
        const rows = Array.from(list.children).map((row) => (descendantTextRects(row).length > 0 ? columnsOf(row) : null));
        const tops = Array.from(list.children).map((row) => rectOf(row).top);
        const isStacked = tops.every((top, index) => index === 0 || top > tops[index - 1] + tolerance);
        if (!isStacked || rows.some((row) => !row || row.length !== rows[0].length)) return [];
        const drift = Math.max(...rows[0].map((_, column) => Math.max(...rows.map((row) => row[column])) - Math.min(...rows.map((row) => row[column]))));
        return drift > tolerance ? [finding(list, `the same column starts up to ${Math.round(drift)}px apart from row to row`)] : [];
      });
    },

    lineRunt: (threshold) => measureLineRunts(page, { describe, elementsOf }, threshold),

    lowerPart: ({ maximumImbalance, maximumEmptyShare, footerMaximum, ruleMaximum }) => {
      const frame = rectOf(page);
      if (styleOf(page).backgroundImage.includes("url(")) return [];
      const textRects = shownParts().flatMap((element) => ownTextRects(element));
      const holdsNoWords = (element) => descendantTextRects(element).length === 0 || styleOf(element).backgroundImage.includes("url(");
      const shapeRects = drawnBoxes((element) => readsAsBox(element) && holdsNoWords(element)).filter((rect) => !isRule(rect, ruleMaximum));
      const spans = spansWithin([...textRects, ...shapeRects], frame);
      if (spans.length === 0) return [];
      const above = spans[0].top;
      const below = frame.height - Math.max(...spans.map((span) => span.bottom));
      const shareOf = (height) => `${Math.round((height / frame.height) * 100)}%`;
      if (below - above > frame.height * maximumImbalance) return [finding(page, `the lowest ${shareOf(below)} of the page holds nothing, against ${shareOf(above)} above the first part`)];
      const band = widestEmptyBand([...textRects, ...shapeRects], frame);
      const footer = frame.height - below - band.bottom;
      const isOverAFooter = footer > 0 && footer <= frame.height * footerMaximum;
      return isOverAFooter && band.bottom - band.top > frame.height * maximumEmptyShare ? [finding(page, `${shareOf(band.bottom - band.top)} of the page is empty between its content and the last lines at its foot`)] : [];
    },

    textSize: ({ bodyMinimum, captionMinimum, bodyCharacters, bodyWords }) => {
      const isSetByItsHost = (element) => element.closest("figure[data-chart], [data-native-chart], sup, sub");
      const drawnSize = (element) => {
        const drawing = Array.from(page.querySelectorAll("svg")).find((candidate) => candidate.contains(element));
        const [, , across, down] = (drawing?.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
        if (!(across > 0 && down > 0)) return fontSize(element);
        const size = parseFloat(element.closest("[font-size]")?.getAttribute("font-size")) || fontSize(element);
        return size * Math.min(rectOf(drawing).width / across, rectOf(drawing).height / down);
      };
      const ownText = (element) => Array.from(element.childNodes).filter((node) => node.nodeType === Node.TEXT_NODE).map((node) => node.textContent.trim()).join(" ").trim();
      const isBody = (element) => {
        const text = ownText(element);
        return ["LI", "TD", "DD", "BLOCKQUOTE"].includes(element.tagName.toUpperCase()) || text.length >= bodyCharacters || text.split(/\s+/).length >= bodyWords;
      };
      const labels = Array.from(page.querySelectorAll("svg text, svg tspan")).filter(ownText);
      return [...textElements().filter((element) => !element.closest("svg")), ...labels].filter((element) => !isSetByItsHost(element)).flatMap((element) => {
        const minimum = isBody(element) ? bodyMinimum : captionMinimum;
        const size = drawnSize(element);
        return size < minimum - 0.01 ? [finding(element, `${Math.round(size * 10) / 10}px, under ${Math.round(minimum * 10) / 10}px for ${isBody(element) ? "body text" : "a caption or label"}`)] : [];
      });
    },
  };

  const findings = rules.flatMap((rule) => measures[rule.measure](rule.threshold).map((found) => ({ code: rule.code, ...found })));
  const superseded = new Set(rules.filter((rule) => findings.some((found) => found.code === rule.code)).flatMap((rule) => rule.supersedes || []));
  return findings.filter((found) => !superseded.has(found.code));
}

const isNear = (first, second, tolerance) => Math.abs(first - second) <= tolerance * Math.max(first, second);

const distinctPositions = (values, tolerance) =>
  [...values].sort((first, second) => first - second).reduce((kept, value) => (kept.length && value - kept[kept.length - 1] <= tolerance ? kept : [...kept, value]), []);

const equalSizeGroups = (cards, sizeTolerance) =>
  cards.reduce((groups, card) => {
    const group = groups.find(([first]) => isNear(first.rect.width, card.rect.width, sizeTolerance) && isNear(first.rect.height, card.rect.height, sizeTolerance));
    if (group) group.push(card);
    else groups.push([card]);
    return groups;
  }, []);

const groupArea = (cards) => {
  const left = Math.min(...cards.map((card) => card.rect.left));
  const top = Math.min(...cards.map((card) => card.rect.top));
  const right = Math.max(...cards.map((card) => card.rect.right));
  const bottom = Math.max(...cards.map((card) => card.rect.bottom));
  return (right - left) * (bottom - top);
};

const arrangementOf = (cards, alignmentTolerance) => {
  const rows = distinctPositions(cards.map((card) => card.rect.top), alignmentTolerance).length;
  const columns = distinctPositions(cards.map((card) => card.rect.left), alignmentTolerance).length;
  if (rows === 1) return { arrangement: "row", rows, columns };
  if (columns === 1) return { arrangement: "column", rows, columns };
  return rows * columns === cards.length ? { arrangement: "grid", rows, columns } : null;
};

export function measureComposition(page, threshold, tools) {
  const { minimumShareOfPage, sizeTolerance, alignmentTolerance } = threshold;
  const { rectOf, isCard, shownParts } = boxReader(page, tools);
  const pageArea = areaOf(rectOf(page));
  const cards = shownParts().filter(isCard).map((element) => ({ element, rect: rectOf(element) }));
  const arranged = equalSizeGroups(cards, sizeTolerance)
    .filter((group) => group.length >= 2 && groupArea(group) >= pageArea * minimumShareOfPage)
    .map((group) => ({ group, area: groupArea(group), shape: arrangementOf(group, alignmentTolerance) }))
    .filter(({ shape }) => shape !== null)
    .sort((first, second) => second.area - first.area);
  if (arranged.length === 0) return null;
  const { group, shape } = arranged[0];
  return { ...shape, count: group.length, ...tools.describe(group[0].element) };
}

