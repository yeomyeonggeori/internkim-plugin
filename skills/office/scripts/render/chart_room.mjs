const flatCharts = "figure[data-full-height]";
const halvings = 6;

function isPositioned(element) {
  return ["absolute", "fixed"].includes(getComputedStyle(element).position);
}

export function flowBottom(element) {
  return Array.from(element.children)
    .filter((child) => !isPositioned(child) && getComputedStyle(child).display !== "none")
    .reduce((lowest, child) => Math.max(lowest, child.getBoundingClientRect().bottom, flowBottom(child)), -Infinity);
}

export function innerBottom(element) {
  const style = getComputedStyle(element);
  return element.getBoundingClientRect().bottom - (parseFloat(style.paddingBottom) || 0) - (parseFloat(style.borderBottomWidth) || 0);
}

function holdersOf(chart, page) {
  const holders = [];
  for (let holder = chart.element.parentElement; holder && holder !== page.parentElement; holder = holder.parentElement) holders.push(holder);
  return holders;
}

function pinnedBelow(chart, page) {
  const askedBottom = chart.element.getBoundingClientRect().top + chart.asked;
  return Array.from(page.querySelectorAll("*"))
    .filter((element) => isPositioned(element) && !element.contains(chart.element))
    .map((element) => element.getBoundingClientRect().top)
    .filter((top) => top >= askedBottom);
}

function staysInItsPlace(chart, page) {
  const holders = holdersOf(chart, page);
  return holders.every((holder) => flowBottom(holder) <= innerBottom(holder) + 1) && flowBottom(page) <= Math.min(Infinity, ...pinnedBelow(chart, page));
}

function measuredChart(element) {
  return { element, asked: element.firstElementChild.getBoundingClientRect().height, full: Number(element.getAttribute("data-full-height")) };
}

function heightAt(chart, share) {
  return chart.asked + share * (chart.full - chart.asked);
}

function setHeight(element, height) {
  element.style.setProperty("height", `${height}px`);
  element.style.setProperty("flex-shrink", "0");
}

async function largestShare(charts, page, layout, keptFree) {
  const fits = async (share) => {
    charts.forEach((chart) => setHeight(chart.element, heightAt(chart, share) + keptFree));
    await layout.layOut(page);
    return charts.every((chart) => staysInItsPlace(chart, page));
  };
  if (await fits(1)) return 1;
  let [fitting, tooHigh] = [0, 1];
  for (let step = 0; step < halvings; step += 1) {
    const share = (fitting + tooHigh) / 2;
    if (await fits(share)) fitting = share;
    else tooHigh = share;
  }
  return fitting;
}

export async function chartHeights(pages, layout, keptFree) {
  const heights = {};
  for (const page of pages) {
    const charts = Array.from(page.querySelectorAll(flatCharts)).map(measuredChart);
    if (!charts.length) continue;
    const share = await largestShare(charts, page, layout, keptFree);
    charts.forEach((chart) => { heights[chart.element.id] = heightAt(chart, share); });
  }
  return heights;
}
