import fs from "node:fs/promises";
import path from "node:path";
import { fromHtml } from "@takumi-rs/helpers/html";

export const nativeDrawingAttribute = "data-native-drawing";

const fallbackScale = 4;

const round = (value) => Math.round(value * 100) / 100;

function hexColor(color) {
  const channels = (color.match(/[\d.]+/g) || ["0", "0", "0"]).slice(0, 3).map((channel) => Math.round(Number(channel)).toString(16).padStart(2, "0"));
  return `#${channels.join("").toUpperCase()}`;
}

const drawingOf = (host) => (host.localName === "svg" ? host : Array.from(host.children).find((child) => child.localName === "svg"));

function sizedMarkup(svg, color, width, height) {
  const viewBox = svg.getAttribute("viewBox");
  const frame = `xmlns="http://www.w3.org/2000/svg" width="${round(width)}" height="${round(height)}"${viewBox ? ` viewBox="${viewBox}"` : ""}`;
  return svg.outerHTML.replace(/currentColor/gi, color).replace(/^<svg\b([^>]*)>/i, (opening, attributes) => `<svg ${frame}${presentationAttributes(attributes)}>`);
}

function presentationAttributes(attributes) {
  return Array.from(attributes.matchAll(/\s(?:fill|stroke|stroke-width|stroke-linecap|stroke-linejoin)="[^"]*"/g), (match) => match[0]).join("");
}

async function pngOf(renderer, svg, color, width, height) {
  const scaledWidth = Math.ceil(width * fallbackScale);
  const scaledHeight = Math.ceil(height * fallbackScale);
  const node = fromHtml(`<div style="display:flex;width:${scaledWidth}px;height:${scaledHeight}px">${sizedMarkup(svg, color, scaledWidth, scaledHeight)}</div>`).node;
  return renderer.render(node, { width: scaledWidth, height: scaledHeight, format: "png" });
}

async function writeDrawing(renderer, directory, host, origin, fileStem) {
  const svg = drawingOf(host);
  const rect = svg.getBoundingClientRect();
  const width = rect.right - rect.left;
  const height = rect.bottom - rect.top;
  const color = hexColor(getComputedStyle(host).color);
  await fs.writeFile(path.join(directory, `${fileStem}.svg`), sizedMarkup(svg, color, width, height));
  await fs.writeFile(path.join(directory, `${fileStem}.png`), await pngOf(renderer, svg, color, width, height));
  svg.replaceChildren();
  return {
    name: host.getAttribute(nativeDrawingAttribute),
    box: { left: round(rect.left - origin.left), top: round(rect.top - origin.top), right: round(rect.right - origin.left), bottom: round(rect.bottom - origin.top) },
    svg: `${fileStem}.svg`,
    png: `${fileStem}.png`,
  };
}

function isDrawn(host) {
  const svg = drawingOf(host);
  if (!svg) return false;
  const rect = svg.getBoundingClientRect();
  return rect.right > rect.left && rect.bottom > rect.top;
}

export async function extractNativeDrawings({ pages, renderer, directory }) {
  await fs.mkdir(directory, { recursive: true });
  const layouts = [];
  for (const [pageIndex, page] of pages.entries()) {
    const origin = page.getBoundingClientRect();
    const hosts = Array.from(page.querySelectorAll(`[${nativeDrawingAttribute}]`)).filter(isDrawn);
    const drawings = [];
    for (const [drawingIndex, host] of hosts.entries()) drawings.push(await writeDrawing(renderer, directory, host, origin, `drawing.${String(pageIndex + 1).padStart(3, "0")}.${drawingIndex + 1}`));
    layouts.push({ drawings });
  }
  return layouts;
}
