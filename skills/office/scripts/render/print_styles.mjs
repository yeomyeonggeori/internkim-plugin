import { fromHtml } from "@takumi-rs/helpers/html";
import { mediaMatcher } from "./css_cascade.mjs";
import { parseDeclarations, parseStylesheet, specificityOf, splitTopLevel, splitWords, withoutPseudoElement } from "./css_parse.mjs";
import { resolveLength, substituteVariables } from "./css_values.mjs";

const ruleAttribute = "data-print-rule";
const unreadableValue = "0 0 0 unreadable(1) %%";
const handledAtRules = new Set(["@page", "@charset", "@keyframes", "@-webkit-keyframes", "@property"]);
const offPaperProperties = /^(-(webkit|moz|ms|o)-.*|(print-)?color-adjust|color-scheme|cursor|pointer-events|user-select|touch-action|resize|appearance|caret-color|accent-color|will-change|scroll(bar)?-.*|overscroll-.*|transition(-.*)?|text-rendering|text-size-adjust|font-optical-sizing|shape-rendering|content-visibility|container(-.*)?|hyphens|line-break|text-justify|empty-cells|unicode-bidi|background-attachment|page)$/;
const propertyAliases = { "word-wrap": "overflow-wrap", "grid-gap": "gap", "grid-row-gap": "row-gap", "grid-column-gap": "column-gap" };
const fontSizeWord = /^((xx?-|xxx-)?(small|large)|medium|smaller|larger|[\d.]+(%|[a-z]+)|(calc|min|max)\(.*\))$/i;
const shadowLayers = 10;
const initialFontSize = 16;
const lineKeywords = new Set(["auto", "span", "inherit", "initial", "unset"]);

const namesALine = (value) => value.split("/").some((part) => splitWords(part).some((word) => /^[a-z_][\w-]*$/i.test(word) && !lineKeywords.has(word.toLowerCase())));
const lengthsOf = (shadow) => splitWords(shadow).filter((word) => /^(-?[\d.]|calc\()/.test(word));
const isBlurred = (shadow) => parseFloat(lengthsOf(shadow)[2]) > 0;

const undrawnValues = [
  { properties: ["grid-template-areas"], isUndrawn: (value) => value !== "none", advice: "place each item with grid-column and grid-row numbers" },
  { properties: ["grid-area", "grid-column", "grid-row", "grid-column-start", "grid-column-end", "grid-row-start", "grid-row-end"], isUndrawn: namesALine, advice: "name lines by number, such as grid-column: 1 / 3" },
  { properties: ["filter"], isUndrawn: (value) => /\b(blur|drop-shadow)\(/i.test(value), advice: "use box-shadow for a shadow, and prepare a blurred picture as an image" },
  { properties: ["backdrop-filter"], isUndrawn: (value) => value !== "none", advice: "give the panel a solid or translucent background" },
  { properties: ["text-shadow"], isUndrawn: (value) => splitTopLevel(value, ",").some(isBlurred), advice: "use a shadow without blur, or none" },
  { properties: ["font-variant", "font-variant-caps"], isUndrawn: (value) => /small-caps/i.test(value), advice: "use uppercase with a smaller size" },
  { properties: ["outline", "outline-width", "outline-style"], isUndrawn: (value) => !/^(none|0)/.test(value), advice: "use a border" },
  { properties: ["font-style"], isUndrawn: (value) => /^(italic|oblique)/.test(value), advice: "the skill's fonts have no italic; set the words apart by weight, color or size" },
  { properties: ["text-decoration-style"], isUndrawn: (value) => value !== "solid", advice: "use a solid line or a border" },
];

const unreadPropertyAdvice = [
  { matches: /^column(s|-(count|width|rule|span|fill).*)$/, advice: "lay the columns out with display: grid" },
  { matches: /^(fill|stroke)(-.*)?$/, advice: "write it as an attribute on the SVG's own shapes" },
  { matches: /^(grid|grid-template)$/, advice: "write grid-template-columns and grid-template-rows" },
  { matches: /^counter-/, advice: "write the numbers in the text" },
  { matches: /^(writing-mode|text-orientation)$/, advice: "set the text horizontally" },
  { matches: /-(inline|block)(-(start|end))?(-(width|style|color))?$|^(inline|block)-size$/, advice: "write the physical property, such as border-left or width" },
];

export function createPrintStyles({ document, renderer, viewport, bytesOf, baseCss, families, defaultFamily }) {
  const verdicts = new Map();
  const pictures = new Map();
  const undrawn = new Map();
  const drawnFamilies = new Map();
  const matchesPrint = mediaMatcher(viewport, "print");

  const report = (text, place, reason) => {
    if (!undrawn.has(text)) undrawn.set(text, { text, place, reason });
  };

  async function readingProblem(property, value) {
    const probe = document.createElement("div");
    probe.setAttribute("style", `${property}: ${value}`);
    try {
      await renderer.measure(fromHtml(probe.outerHTML).node, { width: 1, height: 1 });
      return null;
    } catch (error) {
      return String(error.message);
    }
  }

  async function isRead(property) {
    if (!verdicts.has(property)) verdicts.set(property, (await readingProblem(property, unreadableValue)) !== null);
    return verdicts.get(property);
  }

  function familyStack(value) {
    const names = splitTopLevel(value, ",").map((name) => name.trim().replace(/^["']|["']$/g, ""));
    const drawn = [...new Set(names.map((name) => families[name.toLowerCase()]).filter(Boolean)), defaultFamily];
    names.forEach((name) => drawnFamilies.set(name, families[name.toLowerCase()] || drawn[0]));
    return drawn.map((name) => `"${name}"`).join(", ");
  }

  function fontLonghands(value) {
    const words = splitWords(value.replace(/\s*\/\s*/g, "/"));
    const sizeAt = words.findIndex((word) => fontSizeWord.test(word.split("/")[0]));
    if (sizeAt < 0 || sizeAt === words.length - 1) return null;
    const [size, lineHeight = "normal"] = words[sizeAt].split("/");
    const leading = words.slice(0, sizeAt);
    return {
      "font-style": leading.find((word) => /^(italic|oblique)$/i.test(word)) || "normal",
      "font-weight": leading.find((word) => /^(bold|bolder|lighter|\d+)$/i.test(word)) || "normal",
      "font-size": size,
      "line-height": lineHeight,
      "font-family": words.slice(sizeAt + 1).join(" "),
    };
  }

  function softShadow(shadow) {
    if (!isBlurred(shadow)) return shadow;
    const words = splitWords(shadow);
    const isInset = words.includes("inset");
    const [x, y, blur, spread = "0px"] = lengthsOf(shadow);
    const color = words.find((word) => word !== "inset" && !lengthsOf(shadow).includes(word)) || "currentcolor";
    const context = { fontSize: initialFontSize, rootFontSize: initialFontSize, viewportWidth: viewport.width, viewportHeight: viewport.height };
    const reach = resolveLength(blur, context);
    const layerColor = `color-mix(in srgb, ${color} ${Math.round(1000 / shadowLayers) / 10}%, transparent)`;
    const layers = Array.from({ length: shadowLayers }, (unused, index) => {
      const offset = reach * (0.5 - (index + 0.5) / shadowLayers);
      return `${isInset ? "inset " : ""}${x} ${y} 0 ${Math.round((resolveLength(spread, context) + offset) * 100) / 100}px ${layerColor}`;
    });
    return layers.join(", ");
  }

  function expanded({ property: written, value, important }) {
    const property = propertyAliases[written] || written;
    if (property === "font") {
      const longhands = fontLonghands(value);
      if (longhands) return Object.entries(longhands).flatMap(([name, part]) => expanded({ property: name, value: part, important }));
    }
    if (property === "font-family") return [{ property, value: /^(inherit|initial|unset)$/i.test(value) ? value : familyStack(value), important }];
    if (property === "box-shadow") return [{ property, value: splitTopLevel(value, ",").map((shadow) => softShadow(shadow.trim())).join(", "), important }];
    return [{ property, value, important }];
  }

  function pictureProblem(value) {
    for (const [, , source] of value.matchAll(/url\(\s*(["']?)(.*?)\1\s*\)/gi)) {
      if (source.startsWith("data:")) continue;
      const data = bytesOf(source);
      if (!data) return `${source} is not a file beside the page; save the picture there and name it`;
      pictures.set(source, data);
    }
    return null;
  }

  async function problemOf(property, value) {
    const refused = undrawnValues.find((entry) => entry.properties.includes(property) && entry.isUndrawn(value.toLowerCase()));
    if (refused) return refused.advice;
    if (!(await isRead(property))) return unreadPropertyAdvice.find((entry) => entry.matches.test(property))?.advice || "the renderer has no such property";
    const problem = await readingProblem(property, value);
    if (!problem) return pictureProblem(value);
    return `the renderer reads ${(problem.match(/.*expected (?:a value of )?(.*?)\.?$/s) || [null, "another value"])[1]}`;
  }

  async function drawable(declarations, customProperties, place) {
    const kept = [];
    for (const declaration of declarations) {
      if (declaration.property.startsWith("--")) {
        kept.push(declaration);
        continue;
      }
      const value = substituteVariables(declaration.value, customProperties).trim();
      const written = `${declaration.property}: ${declaration.value}`;
      if (!value) {
        report(written, place, "the variable it names is never set");
        continue;
      }
      const parts = expanded({ ...declaration, value });
      const isRewritten = parts.length > 1 || parts[0].value !== value;
      for (const part of parts) {
        if (offPaperProperties.test(part.property) && !(await isRead(part.property))) continue;
        const problem = await problemOf(part.property, part.value);
        if (problem) report(written, place, problem);
        else kept.push(isRewritten ? part : { ...part, value: declaration.value });
      }
    }
    return kept;
  }

  const declarationsText = (declarations) => declarations.map(({ property, value, important }) => `${property}: ${value}${important ? " !important" : ""}`).join("; ");

  function markedSelector(selector, number) {
    const { pseudoElement } = specificityOf(selector);
    let matched;
    try {
      matched = document.querySelectorAll(withoutPseudoElement(selector));
    } catch {
      report(selector, selector, "the renderer cannot read this selector");
      return null;
    }
    for (const element of matched) element.setAttribute(ruleAttribute, `${element.getAttribute(ruleAttribute) || ""} ${number}`.trim());
    return { selector: `[${ruleAttribute}~="${number}"]${pseudoElement ? `::${pseudoElement}` : ""}`, pseudoElement };
  }

  function drawsPseudoElement(pseudoElement, selector) {
    if (!pseudoElement || pseudoElement === "before" || pseudoElement === "after") return true;
    if (pseudoElement !== "selection" && pseudoElement !== "placeholder") report(selector, selector, pseudoElement === "marker" ? "set list-style: none and draw the mark with ::before" : "only ::before and ::after are drawn; put the text in an element of its own");
    return false;
  }

  function rootFontSize(rules) {
    const written = rules
      .flatMap(({ selectors, declarations }) => selectors.filter((selector) => /^(html|:root)$/i.test(selector.trim())).flatMap((selector) => declarations.map((declaration) => ({ ...declaration, selector }))))
      .flatMap(({ property, value }) => (property === "font" ? [fontLonghands(value)?.["font-size"]] : property === "font-size" ? [value] : []))
      .filter(Boolean)
      .at(-1);
    return (written && resolveLength(written, { fontSize: initialFontSize, rootFontSize: initialFontSize, percentBase: initialFontSize, viewportWidth: viewport.width, viewportHeight: viewport.height })) || initialFontSize;
  }

  const measuredFrom = (rootSize) => (declaration) =>
    rootSize === initialFontSize ? declaration : { ...declaration, value: declaration.value.replace(/(?<![\w#.-])(-?\d*\.?\d+)rem\b/gi, (unused, count) => `${Math.round(count * rootSize * 1000) / 1000}px`) };

  function writtenRules(styles) {
    const skipped = (atName, prelude) => {
      if (handledAtRules.has(atName)) return;
      report(prelude, atName, atName === "@font-face" ? "pages are drawn with the skill's own fonts" : "write the rules it holds in this file's own <style>");
    };
    return styles.flatMap((style) => parseStylesheet(style.textContent, matchesPrint, skipped));
  }

  function customPropertiesOf(rules, styled) {
    const declarations = [...rules.flatMap((rule) => rule.declarations), ...styled.flatMap((element) => parseDeclarations(element.getAttribute("style")))];
    return new Map(declarations.filter(({ property }) => property.startsWith("--")).map(({ property, value }) => [property, value]));
  }

  async function printedRules(rules, customProperties) {
    const printed = [];
    for (const { selectors, declarations } of rules) {
      const kept = declarationsText(await drawable(declarations, customProperties, selectors.join(", ")));
      for (const selector of kept ? selectors : []) {
        const { specificity, pseudoElement } = specificityOf(selector);
        const marked = drawsPseudoElement(pseudoElement, selector) ? markedSelector(selector, printed.length + 1) : null;
        printed.push({ specificity, text: marked ? `${marked.selector} { ${kept} }` : "" });
      }
    }
    return printed.sort((first, second) => first.specificity - second.specificity).map((rule) => rule.text).filter(Boolean);
  }

  async function prepare() {
    const isOutsideDrawings = (element) => !element.closest("svg");
    const styles = Array.from(document.querySelectorAll("style")).filter(isOutsideDrawings);
    const styled = Array.from(document.querySelectorAll("[style]")).filter(isOutsideDrawings);
    const asWritten = writtenRules(styles);
    const inPixels = measuredFrom(rootFontSize(asWritten));
    const rules = asWritten.map((rule) => ({ ...rule, declarations: rule.declarations.map(inPixels) }));
    const baseRules = baseCss.flatMap((text) => parseStylesheet(text, matchesPrint));
    const customProperties = customPropertiesOf([...baseRules, ...rules], styled);
    const printed = await printedRules(rules, customProperties);
    for (const element of styled) element.setAttribute("style", declarationsText(await drawable(parseDeclarations(element.getAttribute("style")).map(inPixels), customProperties, `<${element.localName} style>`)));
    for (const element of document.querySelectorAll("svg [font-family], svg[font-family]")) element.setAttribute("font-family", familyStack(element.getAttribute("font-family")));
    styles.forEach((style) => style.remove());
    return printed.join("\n");
  }

  return {
    prepare,
    undrawn: () => Array.from(undrawn.values()),
    drawnFamilies: () => Object.fromEntries(drawnFamilies),
    images: () => Array.from(pictures, ([src, data]) => ({ src, data })),
  };
}
