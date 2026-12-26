import { execFile } from "node:child_process";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { familyNames } from "./css_parse.mjs";

const scriptsDirectory = fileURLToPath(new URL("..", import.meta.url));

function leaningElements(element, styles) {
  const below = Array.from(element.children).flatMap((child) => leaningElements(child, styles));
  return styles.getComputedStyle(element).fontStyle === "normal" ? below : [element, ...below];
}

function ownText(element) {
  return Array.from(element.childNodes).filter((node) => node.nodeType === 3).map((node) => node.textContent).join("");
}

function charactersOf(elements) {
  const text = elements.map(ownText).join("");
  return [...new Set(text + text.toUpperCase() + text.toLowerCase())].join("");
}

async function slantedCopies(fonts, characters, { python, directory }) {
  const orders = fonts.map((font, index) => ({ source: font.path, weight: font.weight, characters, target: path.join(directory, `slanted-${index}.ttf`) }));
  const orderPath = path.join(directory, "slanted-faces.json");
  await fs.writeFile(orderPath, JSON.stringify(orders));
  await promisify(execFile)(python, ["-m", "fonts.slanted_faces", orderPath], { cwd: scriptsDirectory });
  return Promise.all(fonts.map(async (font, index) => ({ ...font, style: "italic", data: await fs.readFile(orders[index].target) })));
}

// takumi-pdf before 0.18.2 leans an italic it has no face for to the left, from the top of its block (kane50613/takumi issue 2145).
export async function slantedFaces(pages, styles, fonts, fontMaking) {
  const elements = pages.flatMap((page) => leaningElements(page, styles));
  const families = new Set(elements.flatMap((element) => familyNames(styles.getComputedStyle(element).fontFamily)));
  const upright = fonts.filter((font) => font.style === "normal" && (families.has(font.family.toLowerCase()) || families.has(font.generic)));
  const characters = charactersOf(elements);
  return characters.trim() && upright.length ? slantedCopies(upright, characters, fontMaking) : [];
}
