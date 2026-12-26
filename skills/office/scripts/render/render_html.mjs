import fs from "node:fs/promises";
import { readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";
import vm from "node:vm";
import { parseHTML } from "linkedom";
import { Renderer } from "@takumi-rs/core";
import { fromHtml } from "@takumi-rs/helpers/html";
import { render as renderPdf } from "takumi-pdf";
import { createBackdropSampler, hiddenTextStyle } from "./backdrop_pixels.mjs";
import { familyNames, withUnshrinkingFlex } from "./css_parse.mjs";
import { snapBorderWidths } from "./border_widths.mjs";
import { chartHeights } from "./chart_room.mjs";
import { exportedAfterShapeAttribute, exportedBeforeShapeAttribute, exportedShapeAttribute, extractBoxLayout, hideExportedBoxes } from "./box_layout.mjs";
import { writeContactSheets } from "./contact_sheets.mjs";
import { readFontMetrics } from "./font_metrics.mjs";
import { resampleImages } from "./image_resampling.mjs";
import { dataURIBytes, imageSize, isVectorImage } from "./image_size.mjs";
import { generatedContentStyle, materializeGeneratedContent } from "./generated_content.mjs";
import { createInlineStyleFilter } from "./inline_styles.mjs";
import { createLayout, documentFragmentHtml } from "./layout_shim.mjs";
import { extractNativeCharts } from "./native_charts.mjs";
import { attachConnectorShapes, extractNativeConnectors } from "./native_connectors.mjs";
import { extractNativeTables, hideNativeTables, nativeCellAttribute, nativeTableAttribute } from "./native_tables.mjs";
import { foldOpacityIntoPaint } from "./pdf_opacity.mjs";
import { measurePageBoxes } from "./page_boxes.mjs";
import { measurePageGeometry } from "./page_geometry.mjs";
import { settlePrintLayout } from "./print_layout.mjs";
import { slantedFaces } from "./slanted_faces.mjs";
import { createPrintStyles } from "./print_styles.mjs";
import { analyzePagePixels } from "./page_pixels.mjs";
import { textRoom } from "./text_room.mjs";
import { exportedListAttribute, exportedTextAttribute, extractTextLayout, hideExportedText, insertMarkerProbes, markerProbeAttribute, markerProbeHostId } from "./text_layout.mjs";

const pageAttribute = "data-render-page";
const chartRoomKeptFree = 16;
const resetStyle = "html, body { margin: 0 !important; padding: 0 !important; }";
const textAttributes = { exportedTextAttribute, exportedListAttribute, markerProbeAttribute, markerProbeHostId, nativeCellAttribute };
const boxAttributes = { exportedShapeAttribute, exportedBeforeShapeAttribute, exportedAfterShapeAttribute, nativeTableAttribute };

function createTimer() {
  const started = performance.now();
  const marks = {};
  return {
    mark: (name) => {
      marks[name] = Math.round(performance.now() - started);
    },
    marks,
  };
}

function collectStyles(document, excludedSelector) {
  return Array.from(document.querySelectorAll("style"))
    .filter((style) => !excludedSelector || !style.matches(excludedSelector))
    .map((style) => withUnshrinkingFlex(style.textContent));
}

async function loadFonts(fontRequests) {
  return Promise.all(fontRequests.map(async (font) => {
    const data = await fs.readFile(font.path);
    return { ...font, data, metrics: readFontMetrics(data) };
  }));
}

function registeredFamily(fonts, name) {
  const font = fonts.find((candidate) => candidate.family.toLowerCase() === name || candidate.generic === name);
  return font?.family.toLowerCase();
}

const cssWeights = [100, 200, 300, 400, 500, 600, 700, 800, 900];

function everyWeight(fonts) {
  const nearest = (faces, weight) => faces.reduce((best, face) => (Math.abs(face.weight - weight) < Math.abs(best.weight - weight) ? face : best));
  const families = [...new Set(fonts.map((font) => `${font.family}\u0000${font.style || "normal"}`))];
  const missing = families.flatMap((key) => {
    const faces = fonts.filter((font) => `${font.family}\u0000${font.style || "normal"}` === key);
    return cssWeights.filter((weight) => !faces.some((face) => face.weight === weight)).map((weight) => ({ ...nearest(faces, weight), weight }));
  });
  return [...fonts, ...missing];
}

function registeredFont(font) {
  return { name: font.family, weight: font.weight, style: font.style || "normal", data: font.data, ...(font.generic ? { generic: font.generic } : {}) };
}

function fontChooser(fonts) {
  return (familyList, weight) => {
    const family = familyNames(String(familyList)).map((name) => registeredFamily(fonts, name)).find(Boolean) || fonts[0]?.family.toLowerCase();
    const candidates = fonts.filter((font) => font.family.toLowerCase() === family);
    if (!candidates.length) return null;
    return candidates.reduce((best, font) => (Math.abs(font.weight - weight) < Math.abs(best.weight - weight) ? font : best)).metrics;
  };
}

function imageResolver(baseDirectory) {
  const cache = new Map();
  return (source) => {
    if (!source) return null;
    if (cache.has(source)) return cache.get(source);
    let bytes = null;
    if (source.startsWith("data:")) bytes = dataURIBytes(source);
    else if (!/^[a-z]+:/i.test(source) || source.startsWith("file:")) {
      const filePath = source.startsWith("file:") ? fileURLToPath(source) : path.resolve(baseDirectory, decodeURIComponent(source));
      try {
        bytes = readFileSync(filePath);
      } catch {
        bytes = null;
      }
    }
    cache.set(source, bytes);
    return bytes;
  };
}

function installGlobals(window, document, { basePath, fonts, styles, viewport, bytesOf }) {
  const families = [...new Set(fonts.map((font) => font.family))];
  Object.defineProperty(document, "fonts", { configurable: true, value: { forEach: (callback) => families.forEach((family) => callback({ family, status: "loaded" })), ready: Promise.resolve(), check: () => true } });
  Object.defineProperty(document, "baseURI", { configurable: true, value: pathToFileURL(basePath).href });
  window.getComputedStyle = styles.getComputedStyle;
  window.innerWidth = viewport.width;
  window.innerHeight = viewport.height;
  const imagePrototype = window.HTMLImageElement?.prototype;
  if (imagePrototype) {
    const sizeOf = (image) => {
      const bytes = bytesOf(image.getAttribute("src"));
      return bytes ? imageSize(bytes) : null;
    };
    Object.defineProperty(imagePrototype, "naturalWidth", { configurable: true, get() { return sizeOf(this)?.width || 0; } });
    Object.defineProperty(imagePrototype, "naturalHeight", { configurable: true, get() { return sizeOf(this)?.height || 0; } });
  }
  Object.assign(globalThis, {
    window,
    document,
    getComputedStyle: styles.getComputedStyle,
    Node: window.Node,
    NodeFilter: { SHOW_ALL: 0xffffffff, SHOW_ELEMENT: 1, SHOW_TEXT: 4 },
    SVGElement: window.SVGElement,
  });
}

function runScripts(window, document, selector) {
  if (!selector) return;
  const context = vm.createContext({ window, document, console, Intl, URL, setTimeout, clearTimeout, getComputedStyle: window.getComputedStyle, requestAnimationFrame: (callback) => setTimeout(callback, 0) });
  for (const script of document.querySelectorAll(selector)) {
    if (!script.getAttribute("src")) vm.runInContext(script.textContent, context);
  }
}

function topLevelPages(document, selector) {
  return Array.from(document.querySelectorAll(selector)).filter((page) => !page.parentElement?.closest(selector));
}

function imagesOf(elements, bytesOf) {
  const sources = new Set();
  for (const element of elements) {
    for (const image of [element, ...element.querySelectorAll("img, image")]) {
      const source = image.getAttribute?.("src") || image.getAttribute?.("href");
      if (source && !source.startsWith("data:")) sources.add(source);
    }
  }
  return Array.from(sources).flatMap((source) => {
    const data = bytesOf(source);
    return data ? [{ src: source, data }] : [];
  });
}

function rasterSize(size) {
  return { width: Math.ceil(size.width), height: Math.ceil(size.height) };
}

async function pageDrawing(layout, inlineStyles, page, css, images) {
  const size = rasterSize(layout.sizeOf(page));
  await inlineStyles.prepare([page]);
  const parsed = fromHtml(inlineStyles.filterHtml(documentFragmentHtml([page])));
  return { node: parsed.node, size, options: { width: size.width, height: size.height, css: [...css, resetStyle, ...parsed.css], images } };
}

async function drawPage(renderer, layout, inlineStyles, page, css, images, withPixels) {
  const { node, size, options } = await pageDrawing(layout, inlineStyles, page, css, images);
  const png = await renderer.render(node, { ...options, format: "png" });
  const pixels = withPixels ? analyzePagePixels(await renderer.render(node, { ...options, format: "raw" }), size.width, size.height) : null;
  return { png, pixels, size };
}

async function drawPages(renderer, layout, inlineStyles, pages, css, bytesOf, withPixels) {
  const drawn = [];
  for (const page of pages) drawn.push(await drawPage(renderer, layout, inlineStyles, page, css, imagesOf([page], bytesOf), withPixels));
  return drawn;
}

function pngPath(request, index) {
  return path.join(request.png.directory, `${request.png.prefix}.${String(index + 1).padStart(3, "0")}.png`);
}

async function writeDrawnPages(drawn, pathOf) {
  const written = drawn.map((page, index) => pathOf(index));
  if (written.length) await fs.mkdir(path.dirname(written[0]), { recursive: true });
  await Promise.all(drawn.map((page, index) => fs.writeFile(written[index], page.png)));
  return written;
}

function printOptions(document, print) {
  if (!print) return {};
  const lang = document.documentElement.getAttribute("lang");
  return { metadata: { title: document.title || print.title }, uncoveredText: "placeholder", ...(lang ? { lang } : {}) };
}

function hideDrawnText(pages) {
  const texts = pages.flatMap((page) => Array.from(page.querySelectorAll("svg text"))).map((text) => ({ text, visibility: text.getAttribute("visibility") }));
  texts.forEach(({ text }) => text.setAttribute("visibility", "hidden"));
  return () => texts.forEach(({ text, visibility }) => (visibility === null ? text.removeAttribute("visibility") : text.setAttribute("visibility", visibility)));
}

async function backdropSamplers(renderer, layout, inlineStyles, pages, css, images) {
  const showDrawnText = hideDrawnText(pages);
  const samplers = [];
  for (const page of pages) {
    const { node, size, options } = await pageDrawing(layout, inlineStyles, page, [...css, hiddenTextStyle], images);
    samplers.push(createBackdropSampler(await renderer.render(node, { ...options, format: "raw" }), size));
  }
  showDrawnText();
  return samplers;
}

function sheetHolding(sizes) {
  return { width: Math.max(...sizes.map((size) => size.width)), height: Math.max(...sizes.map((size) => size.height)) };
}

function pdfPageStyle(sizes, sheet) {
  const pageStyles = sizes.map((size, index) => `[${pageAttribute}="${index}"] { margin: ${sheet.height - size.height}px 0 0 !important; break-after: ${index === sizes.length - 1 ? "auto" : "page"}; }`);
  return [`[${pageAttribute}] { overflow: hidden; }`, ...pageStyles].join(" ");
}

async function writePdf(pdfPath, layout, inlineStyles, pages, css, fonts, images, options) {
  const restoreOpacity = foldOpacityIntoPaint(pages, layout.styles);
  await inlineStyles.prepare(pages);
  pages.forEach((page, index) => page.setAttribute(pageAttribute, String(index)));
  const sizes = pages.map(layout.sizeOf);
  const sheet = sheetHolding(sizes);
  const html = inlineStyles.filterHtml(documentFragmentHtml(pages));
  pages.forEach((page) => page.removeAttribute(pageAttribute));
  restoreOpacity();
  const pdf = await renderPdf(html, {
    size: sheet,
    margin: 0,
    fonts: everyWeight(fonts).map(registeredFont),
    css: [...css, resetStyle, pdfPageStyle(sizes, sheet)],
    images,
    ...options,
  });
  await fs.mkdir(path.dirname(pdfPath), { recursive: true });
  await fs.writeFile(pdfPath, pdf);
}

async function writePictures(directory, boxLayouts, bytesOf) {
  const pictures = boxLayouts.flatMap((slide) => slide.shapes).filter((shape) => shape.geometry === "picture");
  const names = new Map([...new Set(pictures.map((picture) => picture.source))].map((source, index) => [source, `picture.${index + 1}`]));
  await fs.mkdir(directory, { recursive: true });
  await Promise.all(Array.from(names, ([source, name]) => fs.writeFile(path.join(directory, name), bytesOf(source))));
  pictures.forEach((picture) => Object.assign(picture, { source: names.get(picture.source) }));
}

async function writeLayers(request, renderer, layout, inlineStyles, document, pages, bytesOf) {
  for (const page of pages) await layout.layOut(page);
  const chartLayouts = extractNativeCharts({ pages });
  const tableLayouts = extractNativeTables({ pages });
  const pageConnectors = extractNativeConnectors({ pages });
  insertMarkerProbes({ ...textAttributes, pages });
  const probeHost = document.getElementById(markerProbeHostId);
  if (probeHost) await layout.layOut(probeHost);
  for (const page of pages) await layout.layOut(page);
  const textLayout = extractTextLayout({ ...textAttributes, pages });
  const boxLayouts = extractBoxLayout({ ...boxAttributes, isRasterImage: (source) => Boolean(bytesOf(source)) && !isVectorImage(bytesOf(source)), pages });
  await writePictures(request.layers, boxLayouts, bytesOf);
  const connectorLayouts = attachConnectorShapes(pageConnectors, exportedShapeAttribute);
  const slides = textLayout.slides.map((slide, index) => ({ ...slide, ...boxLayouts[index], ...chartLayouts[index], ...tableLayouts[index], ...connectorLayouts[index] }));
  hideExportedText(textAttributes);
  hideExportedBoxes(boxAttributes);
  hideNativeTables();
  const css = collectStyles(document, request.excludeStyles);
  const backgrounds = await drawPages(renderer, layout, inlineStyles, pages, [...css, ...(request.extraCss || []), generatedContentStyle], bytesOf, false);
  await writeDrawnPages(backgrounds, (index) => path.join(request.layers, `background.${String(index + 1).padStart(3, "0")}.png`));
  await fs.writeFile(path.join(request.layers, "layout.json"), `${JSON.stringify({ language: textLayout.language, slides }, null, 2)}\n`);
  return slides.length;
}

async function main() {
  const request = JSON.parse(await fs.readFile(process.argv[2], "utf8"));
  const timer = createTimer();
  const { window, document } = parseHTML(await fs.readFile(request.html, "utf8"));
  const basePath = request.basePath || request.html;
  const resolveSource = imageResolver(path.dirname(basePath));
  let resampled = new Map();
  const bytesOf = (source) => resampled.get(source) || resolveSource(source);
  const fonts = await loadFonts(request.fonts);
  const renderer = new Renderer();
  for (const font of everyWeight(fonts)) await renderer.registerFont(registeredFont(font));
  const viewport = request.viewport;
  const print = request.print && createPrintStyles({ document, renderer, viewport, bytesOf, ...request.print });
  const authored = print ? [...request.print.baseCss, await print.prepare()] : collectStyles(document, request.excludeStyles);
  const css = [...authored, ...(request.extraCss || []), generatedContentStyle];
  const inlineStyles = createInlineStyleFilter(renderer);
  const layout = createLayout({ window, document, renderer, styleTexts: css, viewport, pageSelector: request.pageSelector, fontFor: fontChooser(fonts), inlineStyles, picturesIn: (root) => imagesOf([root], bytesOf) });
  installGlobals(window, document, { basePath, fonts, styles: layout.styles, viewport, bytesOf });
  timer.mark("loaded");
  runScripts(window, document, request.scriptSelector);
  await new Promise((resolve) => setTimeout(resolve, 0));
  materializeGeneratedContent(document, topLevelPages(document, request.pageSelector), layout.styles);
  snapBorderWidths(topLevelPages(document, request.pageSelector), layout.styles);
  if (typeof window.renderHook === "function") await window.renderHook((element) => layout.layOut(element));
  const pages = topLevelPages(document, request.pageSelector);
  materializeGeneratedContent(document, pages, layout.styles);
  if (print) await settlePrintLayout(pages, layout);
  const unmapped = [];
  for (const page of pages) unmapped.push(...(await layout.layOut(page)).unmapped);
  timer.mark("laidOut");
  if (request.chartHeights) {
    await fs.writeFile(request.chartHeights, JSON.stringify(await chartHeights(pages, layout, chartRoomKeptFree)));
    return report({ pages: [], unmapped }, inlineStyles, timer);
  }
  const picturesOn = (elements) => [...imagesOf(elements, bytesOf), ...(print ? print.images() : [])];
  const result = { pages: pages.map((page, index) => ({ index: index + 1, ...layout.sizeOf(page) })), unmapped };
  if (request.geometry) {
    const samplers = print ? await backdropSamplers(renderer, layout, inlineStyles, pages, css, picturesOn(pages)) : null;
    await fs.mkdir(path.dirname(request.geometry), { recursive: true });
    await fs.writeFile(request.geometry, `${JSON.stringify({ viewport, renderer: "takumi", slides: measurePageGeometry(pages, request.geometryThresholds, samplers) }, null, 2)}\n`);
    result.geometry = request.geometry;
    timer.mark("geometry");
  }
  if (request.textRoom) {
    await fs.writeFile(request.textRoom, JSON.stringify(await textRoom(pages, layout, request.geometryThresholds)));
    timer.mark("textRoom");
  }
  if (request.boxes) {
    await fs.writeFile(request.boxes, JSON.stringify(measurePageBoxes(pages)));
    timer.mark("boxes");
  }
  if (!request.png && !request.pdf && !request.layers) return report(result, inlineStyles, timer);
  resampled = await resampleImages(renderer, pages, bytesOf);
  timer.mark("resampled");
  if (request.png) {
    const drawn = await drawPages(renderer, layout, inlineStyles, pages, css, bytesOf, Boolean(request.pixels));
    result.png = await writeDrawnPages(drawn, (index) => pngPath(request, index));
    timer.mark("png");
    if (request.pixels) {
      await fs.writeFile(request.pixels, `${JSON.stringify({ pages: drawn.map((page) => page.pixels) }, null, 2)}\n`);
      result.pixels = request.pixels;
    }
    if (request.contactSheets) {
      const sheets = await writeContactSheets(renderer, request.contactSheets, drawn.map((page, index) => ({ number: index + 1, png: page.png, size: page.size || viewport })));
      await fs.writeFile(path.join(request.contactSheets, "contact-sheets.json"), `${JSON.stringify(sheets, null, 2)}\n`);
      result.contactSheets = sheets.map((sheet) => path.join(request.contactSheets, sheet.filename));
      timer.mark("contactSheets");
    }
  }
  if (request.pdf) {
    const pdfFonts = [...fonts, ...(await slantedFaces(pages, layout.styles, fonts, request.fontMaking))];
    await writePdf(request.pdf, layout, inlineStyles, pages, css, pdfFonts, picturesOn(pages), printOptions(document, request.print));
    result.pdf = request.pdf;
    timer.mark("pdf");
  }
  if (request.layers) {
    result.layers = { directory: request.layers, slides: await writeLayers(request, renderer, layout, inlineStyles, document, pages, bytesOf) };
    timer.mark("layers");
  }
  if (print) result.print = { undrawn: print.undrawn(), families: print.drawnFamilies() };
  report(result, inlineStyles, timer);
}

function report(result, inlineStyles, timer) {
  process.stdout.write(`${JSON.stringify({ ...result, droppedStyles: inlineStyles.dropped(), timings: timer.marks })}\n`);
}

main().catch((error) => {
  process.stderr.write(`${error.stack || error}\n`);
  process.exit(1);
});
