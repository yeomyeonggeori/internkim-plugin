import { flowBottom, innerBottom } from "./chart_room.mjs";
import { measurePageGeometry } from "./page_geometry.mjs";

const largestScale = 2;
const mainTextShareOfSheet = 1 / 25;
const halvings = 6;
const placeMeasures = new Set(["inkBoxes", "marginOverrun", "brokenWord"]);
const heldNames = 3;

function textOf(element) {
  return Array.from(element.childNodes).filter((node) => node.nodeType === Node.TEXT_NODE).map((node) => node.textContent.trim()).join("");
}

function sizedElements(page) {
  return [page, ...page.querySelectorAll("*")]
    .filter((element) => !element.closest("svg, figure"))
    .map((element) => ({ element, size: parseFloat(getComputedStyle(element).fontSize), style: element.getAttribute("style"), characters: textOf(element).length }));
}

function setScale(elements, scale) {
  elements.forEach(({ element, size }) => element.style.setProperty("font-size", `${size * scale}px`, "important"));
}

function restore(elements) {
  elements.forEach(({ element, style }) => (style === null ? element.removeAttribute("style") : element.setAttribute("style", style)));
}

function largestWorthReading(page, size) {
  if (size === 0) return 1;
  const { width, height } = page.getBoundingClientRect();
  return Math.min(largestScale, (Math.min(width, height) * mainTextShareOfSheet) / size);
}

async function largestThatFits(fits, largest) {
  let [fitting, tooLarge] = [1, largest];
  for (let step = 0; step < halvings; step += 1) {
    const scale = (fitting + tooLarge) / 2;
    if (await fits(scale)) fitting = scale;
    else tooLarge = scale;
  }
  return fitting;
}

function mainSize(pages) {
  const characters = new Map();
  pages.flatMap((page) => page.elements).forEach((entry) => characters.set(entry.size, (characters.get(entry.size) || 0) + entry.characters));
  return [...characters].reduce((most, entry) => (entry[1] > most[1] ? entry : most), [0, 0])[0];
}

function misplacedTexts(page, thresholds) {
  const designRules = thresholds.designRules.filter((rule) => placeMeasures.has(rule.measure));
  return measurePageGeometry([page], { ...thresholds, designRules })[0].designFindings.map((finding) => finding.text).filter(Boolean);
}

export async function textRoom(pageElements, layout, thresholds) {
  const pages = pageElements.map((page) => ({ page, elements: sizedElements(page), misplaced: new Set(misplacedTexts(page, thresholds)) }));
  const size = mainSize(pages);
  const largest = largestWorthReading(pageElements[0], size);
  if (largest <= 1) return { scale: 1, mainSize: size, held: [] };
  const drawnAt = async ({ page, elements }, scale) => {
    setScale(elements, scale);
    await layout.layOut(page);
  };
  const scales = [];
  for (const measured of pages) {
    scales.push(await largestThatFits(async (scale) => {
      await drawnAt(measured, scale);
      return flowBottom(measured.page) <= innerBottom(measured.page) + 1;
    }, largest));
  }
  const scale = Math.min(...scales);
  const held = [];
  for (const measured of pages) {
    await drawnAt(measured, scale);
    held.push(...misplacedTexts(measured.page, thresholds).filter((text) => !measured.misplaced.has(text)));
    restore(measured.elements);
    await layout.layOut(measured.page);
  }
  return { scale, mainSize: size, held: [...new Set(held)].slice(0, heldNames) };
}
