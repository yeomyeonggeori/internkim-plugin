import { labelSize } from "./drawing_labels.mjs";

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
  const { describe, elementsOf, ownTextRects, descendantTextRects, backgroundShareOfSlide, paintsAbove } = tools;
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

  const spansWithin = (rects, frame) =>
    rects
      .map((rect) => ({ top: Math.max(0, rect.top - frame.top), bottom: Math.min(frame.height, rect.bottom - frame.top) }))
      .filter((span) => span.bottom > span.top)
      .sort((first, second) => first.top - second.top);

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

  const paintedColors = (element) => {
    const style = styleOf(element);
    const borders = sides.filter((side, index) => borderWidths(style)[index] > 0).map((side) => style[`border${side}Color`]);
    const drawn = element.closest("svg") ? ["fill", "stroke", "stop-color"].map((name) => element.getAttribute(name) || "") : [];
    const text = ownTextRects(element).length > 0 ? [style.color] : [];
    return [...text, style.backgroundColor, ...borders, ...drawn].map(parseColor).filter(Boolean);
  };

  const measures = {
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

    lookColors: ({ allowed, tolerance }) => {
      const known = allowed.map((color) => parseColor(`#${color}`));
      const isKnown = (color) => known.some((one) => ["red", "green", "blue"].every((channel) => Math.abs(one[channel] - color[channel]) <= tolerance));
      return elementsOf(page).filter((element) => !element.closest(`[data-native-chart], .kit-logo, ${notesSelector}`)).flatMap((element) => {
        const outside = paintedColors(element).filter((color) => isVisibleColor(color) && !isKnown(color));
        return outside.length ? [finding(element, `painted ${[...new Set(outside.map(hexOf))].join(", ")}`)] : [];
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
      const ownText = (element) => Array.from(element.childNodes).filter((node) => node.nodeType === Node.TEXT_NODE).map((node) => node.textContent.trim()).join(" ").trim();
      const isBody = (element) => {
        const text = ownText(element);
        return ["LI", "TD", "DD", "BLOCKQUOTE"].includes(element.tagName.toUpperCase()) || text.length >= bodyCharacters || text.split(/\s+/).length >= bodyWords;
      };
      const labels = Array.from(page.querySelectorAll("svg text, svg tspan")).filter(ownText);
      return [...textElements().filter((element) => !element.closest("svg")), ...labels].filter((element) => !isSetByItsHost(element)).flatMap((element) => {
        const minimum = isBody(element) ? bodyMinimum : captionMinimum;
        const size = element.closest("svg") ? labelSize(element) : fontSize(element);
        return size < minimum - 0.01 ? [finding(element, `${Math.round(size * 10) / 10}px, under ${Math.round(minimum * 10) / 10}px for ${isBody(element) ? "body text" : "a caption or label"}`)] : [];
      });
    },
  };

  const findings = rules.flatMap((rule) => measures[rule.measure](rule.threshold).map((found) => ({ code: rule.code, ...found })));
  const superseded = new Set(rules.filter((rule) => findings.some((found) => found.code === rule.code)).flatMap((rule) => rule.supersedes || []));
  return findings.filter((found) => !superseded.has(found.code));
}
