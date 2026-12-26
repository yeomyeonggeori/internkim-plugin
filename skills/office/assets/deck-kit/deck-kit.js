(() => {
  const svgNamespace = "http://www.w3.org/2000/svg";
  const barScaleShare = 0.84;
  const barBandFill = 0.6;
  const clusterBandFill = 0.72;
  const clusterGapShare = 0.12;
  const widestClusterBandFill = 0.92;
  const besideLabelGapShare = 0.4;
  const donutCenterWidthShare = 0.5;
  const smallerUnitShare = 0.75;
  const unitGap = "0.07em";
  const lastDigitTag = "kit-last-digit";
  const textNodeType = 3;
  const belowLabelShare = 0.12;
  const leastBar = 0.3;
  const donutRadius = 80;
  const donutLength = 2 * Math.PI * donutRadius;
  const donutGap = 1.5;
  const insideLabelInks = ["var(--on-accent)", "var(--ink)", "var(--paper)"];
  const seriesInks = [2, 3, 4, 5, 6, 7, 8].map((place) => `var(--series-${place})`);
  const restInk = "var(--rest)";
  const endLabelGap = 20;
  const mostLabelShare = 0.45;
  const aboveLabelGap = 14;
  const logoContrastMinimum = 3;
  function slides() {
    return Array.from(document.querySelectorAll("section"));
  }

  function locale() {
    return document.documentElement.getAttribute("lang") || "ko-KR";
  }

  function element(tag, className, style) {
    const created = document.createElement(tag);
    if (className) created.className = className;
    if (style) Object.entries(style).forEach(([name, value]) => created.style.setProperty(name, value));
    return created;
  }

  function svgElement(tag, attributes) {
    const created = document.createElementNS(svgNamespace, tag);
    Object.entries(attributes).forEach(([name, value]) => created.setAttribute(name, String(value)));
    return created;
  }

  function svgLayer(color, viewBox, preserveAspectRatio, shapes) {
    const layer = element("div", "kit-svg-layer", { color });
    const svg = svgElement("svg", { viewBox, preserveAspectRatio });
    shapes.forEach((shape) => svg.appendChild(shape));
    layer.appendChild(svg);
    return layer;
  }

  function percent(value) {
    return `${Math.round(value * 1000) / 1000}%`;
  }




  function decimalsOf(series) {
    return Math.min(2, Math.max(0, ...series.flatMap((item) => item.values).map((value) => (String(value).split(".")[1] || "").length)));
  }


  function spacedUnit(unit) {
    const trimmed = unit.trim();
    return /^\p{Script=Latin}[\p{Script=Latin}\s]/u.test(trimmed) ? " " + trimmed : trimmed;
  }

  function unitParts(text) {
    const trimmed = text.trim();
    const prefix = (/^\p{Sc}+/u.exec(trimmed) || [""])[0];
    return { prefix, unit: spacedUnit(trimmed.slice(prefix.length)) };
  }


  function withUnit(text, parts) {
    return parts.prefix + text + parts.unit;
  }

  function seriesFormats(plan) {
    const decimals = decimalsOf(plan.series);
    const parts = unitParts(plan.unit);
    const formatter = new Intl.NumberFormat(locale(), { maximumFractionDigits: decimals, minimumFractionDigits: decimals });
    return plan.series.map(() => ({ ...parts, decimals, format: (value) => withUnit(formatter.format(value), parts) }));
  }

  function seriesColors(count, lead = 0) {
    const others = Array.from({ length: count }, (_, index) => seriesInks[index % seriesInks.length]);
    return [...others.slice(0, lead), "var(--series-1)", ...others.slice(lead)].slice(0, count);
  }



  function legendFor(series, colors) {
    const legend = element("div", "kit-legend");
    series.forEach((item, index) => {
      const entry = element("span");
      entry.append(element("i", "kit-swatch", { background: colors[index] }), document.createTextNode(item.name));
      legend.appendChild(entry);
    });
    return legend;
  }

  function scaledRange(minimum, maximum) {
    if (maximum === minimum) maximum = minimum + 1;
    return { minimum, maximum, share: (value) => (value - minimum) / (maximum - minimum) };
  }

  function withRoomBelow(low, high) {
    return low < 0 ? low - (high - low) * belowLabelShare : low;
  }

  function niceRange(values, includeZero) {
    const minimum = Math.min(...values);
    const maximum = Math.max(...values);
    if (includeZero) return scaledRange(withRoomBelow(Math.min(0, minimum), Math.max(0, maximum)), Math.max(0, maximum));
    const padding = (maximum - minimum || Math.abs(maximum) || 1) * 0.25;
    return scaledRange(minimum - padding, maximum + padding * 0.6);
  }

  function resolvedChannels(host, color) {
    const probe = element("i", "", { color });
    host.appendChild(probe);
    const channels = (getComputedStyle(probe).color.match(/[\d.]+/g) || []).slice(0, 3).map(Number);
    probe.remove();
    return channels.length === 3 ? channels : null;
  }

  function relativeLuminance(channels) {
    const linear = channels.map((channel) => {
      const share = channel / 255;
      return share <= 0.03928 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
  }

  function contrastRatio(first, second) {
    const [lighter, darker] = [relativeLuminance(first), relativeLuminance(second)].sort((one, other) => other - one);
    return (lighter + 0.05) / (darker + 0.05);
  }

  function insideLabelInk(host, fill) {
    const background = resolvedChannels(host, fill);
    if (!background) return insideLabelInks[0];
    const ranked = insideLabelInks
      .map((ink) => ({ ink, channels: resolvedChannels(host, ink) }))
      .filter(({ channels }) => channels)
      .sort((first, second) => contrastRatio(second.channels, background) - contrastRatio(first.channels, background));
    return ranked.length ? ranked[0].ink : insideLabelInks[0];
  }


  function isMuted(plan, label) {
    return plan.series.length === 1 && Boolean(plan.highlight) && label !== plan.highlight;
  }

  function barColor(plan, seriesIndex, label, colors) {
    return isMuted(plan, label) ? restInk : colors[seriesIndex];
  }

  function valueLabel(text, className, position, point) {
    const label = element("span", `kit-data-label ${className}`.trim(), position);
    label.textContent = text;
    if (point) {
      label.setAttribute("data-series", String(point.series));
      label.setAttribute("data-point", String(point.index));
      if (point.position) label.setAttribute("data-position", point.position);
    }
    return label;
  }


  function bandFill(barCount) {
    return barCount > 1 ? clusterBandFill : barBandFill;
  }

  function barShareOfSlot(barCount) {
    return barCount > 1 ? 1 - clusterGapShare : 1;
  }


  function categoryAxis(chart, className) {
    const area = element("div", `kit-plot-area ${className}`.trim());
    const categories = element("div", `kit-categories ${className ? "kit-line-categories" : ""}`.trim());
    chart.append(area, categories);
    return { area, categories };
  }

  function addSlottedCategory(categories, label) {
    const categoryLabel = element("span", "kit-category kit-slotted");
    categoryLabel.textContent = label;
    categories.appendChild(categoryLabel);
  }


  function renderColumns(plan, chart, formats, areShares) {
    const { area, categories } = categoryAxis(chart, "");
    const colors = seriesColors(plan.series.length);
    const totals = plan.labels.map((_, category) => plan.series.reduce((sum, item) => sum + item.values[category], 0) || 1);
    const range = areShares ? scaledRange(0, 100) : niceRange(plan.series.flatMap((item) => item.values), true);
    const top = (value) => (1 - range.share(value)) * 100;
    const slot = 100 / plan.labels.length;
    const bars = areShares ? 1 : plan.series.length;
    const group = slot * bandFill(bars);
    const barWidth = group / bars;
    const drawnWidth = barWidth * barShareOfSlot(bars);
    const labels = [];
    plan.labels.forEach((label, category) => {
      const left = slot * category + (slot - group) / 2;
      let floor = top(0);
      plan.series.forEach((item, seriesIndex) => {
        const value = item.values[category];
        const point = { series: seriesIndex, index: category };
        if (areShares) {
          const height = (value / totals[category]) * 100;
          floor -= height;
          const segment = element("div", "kit-segment", { left: percent(left), top: percent(floor), width: percent(barWidth), height: percent(height), background: colors[seriesIndex] });
          const written = valueLabel(formats[seriesIndex].format(value), "kit-inside", { left: percent(left + barWidth / 2), top: percent(floor + height / 2), color: insideLabelInk(chart, colors[seriesIndex]) }, point);
          written.segment = segment;
          area.appendChild(segment);
          labels.push(written);
          return;
        }
        const barLeft = left + seriesIndex * barWidth;
        const [barTop, height] = [Math.min(top(value), floor), Math.max(leastBar, Math.abs(floor - top(value)))];
        area.appendChild(element("div", "kit-bar", { left: percent(barLeft + (barWidth - drawnWidth) / 2), top: percent(barTop), width: percent(drawnWidth), height: percent(height), background: barColor(plan, seriesIndex, label, colors) }));
        labels.push(valueLabel(formats[seriesIndex].format(value), `${value < 0 ? "kit-below" : ""}${isMuted(plan, label) ? " kit-muted" : ""}`, { left: percent(barLeft + barWidth / 2), top: percent(value < 0 ? barTop + height : barTop) }, point));
      });
      addSlottedCategory(categories, label);
    });
    area.appendChild(element("div", "kit-baseline", { top: percent(top(0)) }));
    labels.forEach((label) => area.appendChild(label));
    return areShares ? null : range;
  }

  function renderBars(plan, chart, formats) {
    const rows = element("div", "kit-bar-rows");
    chart.appendChild(rows);
    const colors = seriesColors(plan.series.length);
    const range = niceRange(plan.series.flatMap((item) => item.values), true);
    const slot = 100 / plan.labels.length;
    const bars = plan.series.length;
    const group = slot * bandFill(bars);
    const barHeight = group / bars;
    const drawnHeight = barHeight * barShareOfSlot(bars);
    const position = (value) => range.share(value) * 100 * barScaleShare;
    const zero = position(0);
    const labels = element("div", "kit-bar-labels");
    const area = element("div", "kit-bar-area");
    rows.append(labels, area);
    plan.labels.forEach((label, category) => {
      const center = slot * category + slot / 2;
      const categoryLabel = element("span", "kit-category kit-row", { top: percent(center) });
      categoryLabel.textContent = label;
      labels.appendChild(categoryLabel);
      plan.series.forEach((item, seriesIndex) => {
        const value = item.values[category];
        const barTop = center - group / 2 + seriesIndex * barHeight;
        const [left, width] = [Math.min(position(value), zero), Math.max(leastBar, Math.abs(position(value) - zero))];
        area.appendChild(element("div", "kit-bar kit-horizontal", { left: percent(left), top: percent(barTop + (barHeight - drawnHeight) / 2), width: percent(width), height: percent(drawnHeight), background: barColor(plan, seriesIndex, label, colors) }));
        area.appendChild(valueLabel(formats[seriesIndex].format(value), `${value < 0 ? "kit-start" : "kit-end"}${isMuted(plan, label) ? " kit-muted" : ""}`, { left: percent(value < 0 ? left : left + width), top: percent(barTop + barHeight / 2) }, { series: seriesIndex, index: category }));
      });
    });
    area.appendChild(element("div", "kit-baseline kit-vertical", { left: percent(zero) }));
    return scaledRange(range.minimum, range.minimum + (range.maximum - range.minimum) / barScaleShare);
  }


  function polylineLayer(color, points) {
    const line = svgElement("polyline", { points: points.map((point) => point.join(",")).join(" "), fill: "none", stroke: "currentColor", "stroke-width": 5, "stroke-linejoin": "round", "stroke-linecap": "round", "vector-effect": "non-scaling-stroke" });
    return svgLayer(color, "0 0 1000 1000", "none", [line]);
  }

  function addDots(area, values, color, position) {
    values.forEach((value, index) => {
      const isLast = index === values.length - 1;
      const point = position(index, value);
      area.appendChild(element("i", `kit-dot${isLast ? " kit-last" : ""}`, { left: percent(point.x), top: percent(point.y), "border-color": color, background: isLast ? color : "var(--paper)" }));
    });
  }

  function endLabels(series, formats, position) {
    return series.map(({ values }, seriesIndex) => {
      const last = values.length - 1;
      const point = position(last, values[last]);
      return valueLabel(formats[seriesIndex].format(values[last]), "kit-line-end", { left: percent(point.x), top: percent(point.y) }, { series: seriesIndex, index: last, position: "r" });
    });
  }

  function renderLine(plan, chart, formats) {
    const { area, categories } = categoryAxis(chart, "kit-line-area");
    const colors = seriesColors(plan.series.length);
    const range = niceRange(plan.series.flatMap((item) => item.values), false);
    const position = (index, value) => ({ x: ((index + 0.5) * 100) / plan.labels.length, y: (1 - range.share(value)) * 100 });
    plan.series.forEach((item, seriesIndex) => {
      const points = item.values.map((value, index) => [position(index, value).x * 10, position(index, value).y * 10]);
      area.appendChild(polylineLayer(colors[seriesIndex], points));
    });
    plan.series.forEach((item, seriesIndex) => addDots(area, item.values, colors[seriesIndex], position));
    endLabels(plan.series, formats, position).forEach((label) => area.appendChild(label));
    plan.labels.forEach((label) => addSlottedCategory(categories, label));
    area.appendChild(element("div", "kit-baseline kit-faint", { top: "100%" }));
    return range;
  }




  function leadSlice(plan) {
    return Math.max(0, plan.labels.indexOf(plan.highlight));
  }

  function donutRing(plan, colors) {
    const { values } = plan.series[0];
    const ring = element("div", "kit-donut-ring");
    const total = values.reduce((sum, value) => sum + value, 0);
    let turned = 0;
    values.forEach((value, index) => {
      const length = (value / total) * donutLength;
      const slice = svgElement("circle", { cx: 100, cy: 100, r: donutRadius, fill: "none", stroke: "currentColor", "stroke-width": 40, "stroke-dasharray": `${Math.max(0, length - donutGap)} ${donutLength}`, "stroke-dashoffset": -turned, transform: "rotate(-90 100 100)" });
      ring.appendChild(svgLayer(colors[index], "0 0 200 200", "xMidYMid meet", [slice]));
      turned += length;
    });
    const center = element("div", "kit-donut-center");
    const [share, name] = [element("b"), element("span")];
    share.textContent = `${Math.round((values[leadSlice(plan)] / total) * 100)}%`;
    name.textContent = plan.labels[leadSlice(plan)];
    center.append(share, name);
    ring.appendChild(center);
    return ring;
  }

  function renderDonut(plan, chart, formats) {
    const { values } = plan.series[0];
    const colors = seriesColors(values.length, leadSlice(plan));
    const total = values.reduce((sum, value) => sum + value, 0);
    const legend = element("div", "kit-donut-legend");
    plan.labels.forEach((label, index) => {
      const row = element("div");
      const [name, amount] = [element("span"), element("b")];
      name.textContent = label;
      amount.textContent = formats[0].format(values[index]);
      row.append(element("i", "kit-swatch", { background: colors[index] }), name, amount);
      if (plan.unit.trim() !== "%") {
        const share = element("span", "kit-share");
        share.textContent = `${Math.round((values[index] / total) * 100)}%`;
        row.appendChild(share);
      }
      legend.appendChild(row);
    });
    chart.classList.add("kit-donut");
    chart.append(donutRing(plan, colors), legend);
    return null;
  }

  const chartRenderers = {
    column: (plan, chart, formats) => renderColumns(plan, chart, formats, false),
    stacked100: (plan, chart, formats) => renderColumns(plan, chart, formats, true),
    bar: renderBars,
    line: renderLine,
    donut: renderDonut,
  };


  function renderChart(figure) {
    const type = figure.getAttribute("data-chart");
    const plan = JSON.parse(figure.getAttribute("data-plan"));
    const chart = element("div", `kit-chart kit-chart-${type}`);
    figure.insertBefore(chart, figure.firstChild);
    if (plan.series.length > 1) chart.appendChild(legendFor(plan.series, seriesColors(plan.series.length)));
    const formats = seriesFormats(plan);
    const range = chartRenderers[type](plan, chart, formats);
    chart.setAttribute("data-native-chart", "");
    chart.nativeChart = nativeChart(type, plan, formats, range);
  }



  function gapWidth(bars, share = bandFill(bars)) {
    return Math.round(((1 - share) / share) * (bars / barShareOfSlot(bars)) * 100);
  }

  function barOverlap(bars) {
    const drawnShare = barShareOfSlot(bars);
    return drawnShare < 1 ? -Math.round(((1 - drawnShare) / drawnShare) * 100) : 0;
  }

  function pointColors(type, plan) {
    if (type === "donut") return [seriesColors(plan.labels.length, leadSlice(plan))];
    const colors = seriesColors(plan.series.length);
    const isHighlighted = type === "column" || type === "bar";
    return plan.series.map((_, seriesIndex) => plan.labels.map((label) => (isHighlighted ? barColor(plan, seriesIndex, label, colors) : colors[seriesIndex])));
  }

  function nativeChart(type, plan, formats, range) {
    const bars = type === "stacked100" ? 1 : plan.series.length;
    return {
      type,
      labels: plan.labels,
      series: plan.series,
      units: formats.map((format) => format.unit),
      unitPrefixes: formats.map((format) => format.prefix),
      decimals: formats.map((format) => format.decimals),
      valueRange: range && { minimum: range.minimum, maximum: range.maximum },
      gapWidth: gapWidth(bars),
      overlap: barOverlap(bars),
      colors: { series: seriesColors(plan.series.length), points: pointColors(type, plan), axis: type === "line" ? "var(--faint)" : "var(--ink)", background: "var(--paper)" },
      text: { category: ".kit-category", legend: ".kit-legend > span, .kit-donut-legend span" },
    };
  }
  function unsquareRings(rings) {
    rings.forEach((ring) => {
      ring.classList.remove("kit-squared");
      ["width", "height"].forEach((name) => ring.style.removeProperty(name));
    });
  }

  function squareRing(ring, side) {
    ring.style.setProperty("width", `${Math.floor(side)}px`);
    ring.style.setProperty("height", `${Math.floor(side)}px`);
    ring.classList.add("kit-squared");
  }

  async function squareRings(slide, layOut) {
    const rings = Array.from(slide.querySelectorAll(".kit-donut-ring"));
    if (!rings.length) return;
    unsquareRings(rings);
    if (layOut) await layOut(slide);
    rings.forEach((ring) => {
      const box = ring.getBoundingClientRect();
      squareRing(ring, Math.min(box.width, box.height));
    });
    if (layOut) await layOut(slide);
  }

  function boxSize(target) {
    const box = target.getBoundingClientRect();
    return { width: box.right - box.left, height: box.bottom - box.top };
  }
  function fontSize(target) {
    return parseFloat(getComputedStyle(target).fontSize);
  }

  async function fitDonutCenters(slide, layOut) {
    const texts = Array.from(slide.querySelectorAll(".kit-donut-center > b"));
    if (!texts.length) return;
    texts.forEach((text) => text.style.removeProperty("font-size"));
    if (layOut) await layOut(slide);
    texts.forEach((text) => {
      const room = boxSize(text.parentElement).width * donutCenterWidthShare;
      const width = boxSize(text).width;
      if (width > room) text.style.setProperty("font-size", `${Math.floor((fontSize(text) * room) / width)}px`);
      text.parentElement.classList.toggle("kit-long-label", boxSize(text.nextElementSibling).height > 2.5 * fontSize(text.nextElementSibling));
    });
    if (layOut) await layOut(slide);
  }

  const headingSelector = "h1, h3, section:not(.set-cover, .set-statement) > .lead";
  const tightGap = 8;
  function wordBoxes(target) {
    const words = [];
    const range = document.createRange();
    let endsInsideWord = false;
    const visit = (node) => {
      if (node.nodeType !== textNodeType) return Array.from(node.childNodes).forEach(visit);
      for (const match of node.textContent.matchAll(/\S+/g)) {
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        const rects = Array.from(range.getClientRects());
        const width = rects.reduce((sum, rect) => sum + rect.right - rect.left, 0);
        if (endsInsideWord && match.index === 0 && words.length) words.at(-1).width += width;
        else if (rects.length) words.push({ width, top: rects[0].top });
        endsInsideWord = match.index + match[0].length === node.textContent.length;
      }
      if (/\s$/.test(node.textContent)) endsInsideWord = false;
    };
    visit(target);
    return words;
  }

  function lineCount(words, space, width) {
    let lines = 1;
    let used = 0;
    words.forEach((word) => {
      const needed = used ? used + space + word.width : word.width;
      if (used && needed > width) lines += 1;
      used = used && needed > width ? word.width : needed;
    });
    return lines;
  }

  function balancedWidth(words, space, width) {
    const lines = lineCount(words, space, width);
    let [narrow, wide] = [Math.max(...words.map((word) => word.width)), width];
    while (wide - narrow > 1) {
      const middle = (narrow + wide) / 2;
      if (lineCount(words, space, middle) > lines) narrow = middle;
      else wide = middle;
    }
    return Math.ceil(wide);
  }

  async function balanceHeadings(slide, layOut) {
    const headings = Array.from(slide.querySelectorAll(headingSelector));
    headings.forEach((heading) => heading.style.removeProperty("max-width"));
    if (!headings.length) return;
    if (layOut) await layOut(slide);
    const wrapped = headings.map((heading) => ({ heading, words: wordBoxes(heading) })).filter(({ words }) => new Set(words.map((word) => Math.round(word.top / tightGap))).size > 1);
    wrapped.forEach(({ heading, words }) => heading.style.setProperty("max-width", `${balancedWidth(words, fontSize(heading) * wordSpaceShare, boxSize(heading).width) + tightGap}px`));
    if (wrapped.length && layOut) await layOut(slide);
  }

  const headedRows = ".rows, .step-rows, .ask-rows";
  const widestHeadShare = 0.42;

  function writingOf(target) {
    const [words, space] = [wordBoxes(target), fontSize(target) * wordSpaceShare];
    return {
      whole: Math.ceil(sumOf(words.map((word) => word.width)) + space * (words.length - 1)) + tightGap,
      height: (width) => lineCount(words, space, width) * parseFloat(getComputedStyle(target).lineHeight),
    };
  }

  function headWidth(list) {
    const rows = Array.from(list.children).map((item) => [item.querySelector(".head"), item.querySelector(".item-text")]);
    if (rows.some(([head, text]) => !text || boxSize(head).width + boxSize(text).width > boxSize(list).width)) return null;
    const [heads, texts] = [0, 1].map((side) => rows.map((row) => writingOf(row[side].firstElementChild || row[side])));
    const [given, beside] = rows[0].map((part) => boxSize(part).width);
    const total = (width) => sumOf(heads.map((head, place) => Math.max(head.height(width), texts[place].height(beside - (width - given)))));
    const wider = heads.map((head) => head.whole).filter((width) => width > given && width <= boxSize(list).width * widestHeadShare);
    return wider.sort((first, second) => first - second).reduce((best, width) => (total(width) < total(best) ? width : best), given);
  }

  async function fitHeadColumns(slide, layOut) {
    const lists = Array.from(slide.querySelectorAll(headedRows));
    if (!lists.length) return;
    lists.forEach((list) => list.style.removeProperty("--head-width"));
    if (layOut) await layOut(slide);
    lists.map((list) => [list, headWidth(list)]).filter(([, width]) => width).forEach(([list, width]) => list.style.setProperty("--head-width", `${width}px`));
  }

  const columnStep = 8;
  const wordSpaceShare = 0.28;
  const nameWeight = 2;
  const sumOf = (values) => values.reduce((sum, value) => sum + value, 0);

  function cellNeed(cell) {
    const style = getComputedStyle(cell);
    const [words, space, key] = [wordBoxes(cell).map((word) => word.width), fontSize(cell) * wordSpaceShare, cell.querySelector(".key")];
    const aside = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + (key ? boxSize(key).width + parseFloat(getComputedStyle(key).marginRight) : 0) + 2;
    const whole = aside + sumOf(words) + space * Math.max(0, words.length - 1);
    const least = style.whiteSpace === "nowrap" ? whole : aside + Math.max(0, ...words);
    return { whole, least, addedLines: (width) => lineCount(words.map((width) => ({ width })), space, width - aside) - 1 };
  }

  function columnNeed(cells) {
    const needs = cells.map(cellNeed);
    const weight = cells[0].matches(".point") ? nameWeight : 1;
    return { whole: Math.max(...needs.map((need) => need.whole)), least: Math.max(...needs.map((need) => need.least)), addedLines: (width) => weight * sumOf(needs.map((need) => need.addedLines(width))) };
  }

  function evenWidths(columns, room) {
    const first = Math.max(columns[0].whole, room / (2 * columns.length));
    return [first, ...columns.slice(1).map(() => (room - first) / (columns.length - 1))];
  }

  function widthsWithFewestLines(columns, room) {
    const budget = Math.floor(room / columnStep);
    let settled = [{ lines: 0, steps: [] }];
    columns.forEach((column) => {
      const [least, whole] = [Math.ceil(column.least / columnStep), Math.ceil(column.whole / columnStep)];
      const options = Array.from({ length: whole - least + 1 }, (_, place) => ({ steps: least + place, lines: column.addedLines((least + place) * columnStep) }));
      const next = [];
      settled.forEach((held, used) => options.forEach((option) => {
        const total = used + option.steps;
        if (total > budget || next[total] && next[total].lines <= held.lines + option.lines) return;
        next[total] = { lines: held.lines + option.lines, steps: [...held.steps, option.steps] };
      }));
      settled = next;
    });
    const best = settled.reduce((kept, held) => (kept && kept.lines <= held.lines ? kept : held), null);
    if (!best) return null;
    const spare = room - sumOf(best.steps) * columnStep;
    const needed = sumOf(columns.map((column) => column.whole));
    return best.steps.map((steps, place) => steps * columnStep + (spare * columns[place].whole) / needed);
  }

  function columnWidths(columns, room) {
    const even = evenWidths(columns, room);
    const added = (widths) => sumOf(widths.map((width, place) => columns[place].addedLines(width)));
    const fits = even.every((width, place) => width >= columns[place].least);
    if (fits && !added(even)) return even;
    const settled = widthsWithFewestLines(columns, room);
    return fits && settled && added(even) <= added(settled) ? even : settled;
  }

  async function fitTableColumns(slide, layOut) {
    const tables = Array.from(slide.querySelectorAll("table"));
    if (!tables.length) return;
    if (layOut) await layOut(slide);
    tables.forEach((table) => {
      const rows = Array.from(table.querySelectorAll("tr"), (row) => Array.from(row.children));
      const widths = columnWidths(rows[0].map((_, place) => columnNeed(rows.map((row) => row[place]))), boxSize(table).width);
      if (widths) rows[0].forEach((head, place) => head.style.setProperty("width", `${Math.floor(widths[place])}px`));
    });
    if (layOut) await layOut(slide);
  }

  function settingSize(host, name) {
    const probe = element("i", "", { "font-size": `var(--${name})` });
    host.appendChild(probe);
    const size = fontSize(probe);
    probe.remove();
    return size;
  }

  function drawnWidth(target) {
    const range = document.createRange();
    range.selectNodeContents(target);
    const rects = Array.from(range.getClientRects());
    return rects.length ? Math.max(...rects.map((rect) => rect.right)) - Math.min(...rects.map((rect) => rect.left)) : 0;
  }



  function giveLabelsTheirRoom(chart) {
    const widest = Math.max(...Array.from(chart.querySelectorAll(".kit-row")).map(drawnWidth));
    chart.style.setProperty("--label-room", `${Math.ceil(Math.min(widest, boxSize(chart).width * mostLabelShare))}px`);
  }

  function keepBarLabelsInside(chart) {
    const area = chart.querySelector(".kit-bar-area");
    if (!area) return;
    const box = area.getBoundingClientRect();
    const width = box.right - box.left;
    const fitting = Array.from(area.querySelectorAll(".kit-data-label.kit-end")).map((label) => label.getBoundingClientRect()).filter((label) => label.right > box.right).map((label) => ((width - (label.right - label.left)) * width) / (label.left - box.left));
    if (fitting.length) area.style.setProperty("margin-right", `${Math.ceil(width - Math.min(...fitting))}px`);
  }

  function clearEndLabels(labels) {
    const placed = labels.map((label) => ({ label, box: label.getBoundingClientRect() })).sort((first, second) => first.box.top - second.box.top);
    const meetsNext = placed.map(({ box }, index) => index + 1 < placed.length && placed[index + 1].box.top < box.bottom);
    const hasRoomAbove = ({ box }, index) => index === 0 || placed[index - 1].box.bottom < (box.top + box.bottom) / 2 - (box.bottom - box.top) - aboveLabelGap;
    placed.forEach((one, index) => {
      const { label } = one;
      if (!meetsNext[index]) return;
      if (meetsNext[index - 1] || !hasRoomAbove(one, index)) return label.remove();
      label.classList.replace("kit-line-end", "kit-line-above");
      label.setAttribute("data-position", "t");
    });
  }

  async function fitLineEnds(slide, layOut) {
    const charts = Array.from(slide.querySelectorAll(".kit-chart-line"));
    if (!charts.length) return;
    charts.forEach((chart) => chart.style.removeProperty("--end-gutter"));
    if (layOut) await layOut(slide);
    charts.forEach((chart) => {
      const labels = Array.from(chart.querySelectorAll(".kit-line-end, .kit-line-above"));
      const room = boxSize(chart.querySelector(".kit-plot-area")).width;
      const halfSlotShare = 1 / (2 * chart.nativeChart.labels.length);
      const gutter = (Math.max(...labels.map(drawnWidth)) + endLabelGap - room * halfSlotShare) / (1 - halfSlotShare);
      chart.style.setProperty("--end-gutter", `${Math.max(0, Math.ceil(gutter))}px`);
      clearEndLabels(labels.filter((label) => label.matches(".kit-line-end")));
    });
    if (layOut) await layOut(slide);
  }

  async function dropLabelsTallerThanTheirSegment(slide, layOut) {
    const labels = Array.from(slide.querySelectorAll(".kit-inside")).filter((label) => label.segment);
    if (!labels.length) return;
    if (layOut) await layOut(slide);
    labels.filter((label) => boxSize(label.segment).height < boxSize(label).height).forEach((label) => label.remove());
  }

  function scaledAboutItsSlot(bar, slot, scale) {
    const left = parseFloat(bar.style.left);
    const center = (Math.floor(left / slot) + 0.5) * slot;
    bar.style.setProperty("left", percent(center + (left - center) * scale));
    if (bar.style.width) bar.style.setProperty("width", percent(parseFloat(bar.style.width) * scale));
  }

  function widenColumnsToTheirLabels(chart) {
    const labels = Array.from(chart.querySelectorAll(".kit-data-label"));
    const { labels: names, series } = chart.nativeChart;
    if (series.length < 2 || !labels.length) return;
    const slot = 100 / names.length;
    const slotWidth = boxSize(chart.querySelector(".kit-plot-area")).width / names.length;
    const needed = Math.max(...labels.map(drawnWidth)) + besideLabelGapShare * fontSize(labels[0]);
    const band = Math.min(widestClusterBandFill, (needed * series.length) / slotWidth);
    const drawnBand = chart.columnBand ?? clusterBandFill;
    if (band <= drawnBand) return;
    chart.querySelectorAll(".kit-bar, .kit-data-label").forEach((part) => scaledAboutItsSlot(part, slot, band / drawnBand));
    chart.columnBand = band;
    chart.nativeChart.gapWidth = gapWidth(series.length, band);
  }

  async function fitColumnLabels(slide, layOut) {
    const charts = Array.from(slide.querySelectorAll(".kit-chart-column"));
    if (!charts.length) return;
    if (layOut) await layOut(slide);
    charts.forEach(widenColumnsToTheirLabels);
    if (layOut) await layOut(slide);
  }

  async function fitBarLabels(slide, layOut) {
    const charts = Array.from(slide.querySelectorAll(".kit-chart-bar"));
    if (!charts.length) return;
    charts.forEach((chart) => chart.querySelector(".kit-bar-area").style.removeProperty("margin-right"));
    if (layOut) await layOut(slide);
    charts.forEach(giveLabelsTheirRoom);
    if (layOut) await layOut(slide);
    charts.forEach(keepBarLabelsInside);
    if (layOut) await layOut(slide);
  }

  const clearSpace = 0.06;
  const hungSide = 0.02;
  const commaDepth = "0.12em";
  const hungFigures = ".value, .when";
  const largeText = `${hungFigures}, h1, h3, .kit-donut-center > b, .kit-data-label`;

  function digitSides(host) {
    const { fontFamily, fontWeight } = getComputedStyle(host);
    return window.deckKitDigits?.[fontFamily.split(",")[0].replace(/["']/g, "").trim()]?.[fontWeight];
  }

  function spacedRuns(text, sides, tracking) {
    const characters = Array.from(text);
    return characters.reduce((runs, character, index) => {
      const [side, nextSide] = [sides[character]?.[1], sides[characters[index + 1]]?.[0]];
      const isBetweenDigits = side !== undefined && nextSide !== undefined;
      const spacing = isBetweenDigits ? Math.max(tracking, clearSpace - side - nextSide) : tracking;
      const last = runs.at(-1);
      if (last && Math.abs(last.spacing - spacing) < 0.001) last.text += character;
      else runs.push({ text: character, spacing });
      return runs;
    }, []);
  }

  function clearDigits(node, sides) {
    const host = node.parentElement;
    const tracking = (parseFloat(getComputedStyle(host).letterSpacing) || 0) / fontSize(host);
    const runs = spacedRuns(node.textContent, sides, tracking);
    if (runs.every(({ spacing }) => spacing === tracking)) return;
    runs.forEach(({ text, spacing }) => {
      const run = element("kit-digits", "", { "letter-spacing": `${Math.round(spacing * 1000) / 1000}em` });
      run.textContent = text;
      host.insertBefore(run, node);
    });
    node.remove();
  }

  function clearBelowCommas(figure) {
    if (figure.textContent.includes(",")) figure.style.setProperty("margin-bottom", commaDepth);
  }

  function hangDigit(figure, sides) {
    const opening = sides[figure.textContent.trim()[0]];
    if (!opening) return;
    const bearing = Math.round(Math.max(0, opening[0] - hungSide) * 1000) / 1000;
    figure.style.setProperty("margin-left", `-${bearing}em`);
    if (figure.matches(".when")) figure.style.setProperty("margin-right", `${bearing}em`);
    figure.setAttribute("data-kit-bearing", String(bearing));
  }

  function numberNodes(node) {
    if (node.nodeType === textNodeType) return /\d/.test(node.textContent) ? [node] : [];
    return Array.from(node.childNodes).flatMap(numberNodes);
  }

  function spaceDigits() {
    document.querySelectorAll(largeText).forEach((text) => {
      const sides = digitSides(text);
      if (!sides) return;
      if (text.matches(hungFigures)) {
        hangDigit(text, sides);
        clearBelowCommas(text);
      }
      numberNodes(text).filter((node) => digitSides(node.parentElement) === sides && !node.parentElement.closest("kit-digits")).forEach((node) => clearDigits(node, sides));
    });
  }

  function lastTextNode(node) {
    if (!node) return null;
    return node.nodeType === textNodeType ? node : lastTextNode(node.lastChild);
  }

  function raiseSmallShares() {
    document.querySelectorAll(".value :is(.unit, .qualifier), .part-sign").forEach((share) => {
      if (fontSize(share) < settingSize(share.closest("section"), "size-small")) share.style.setProperty("font-size", "var(--size-small)");
    });
  }

  function separateUnits() {
    document.querySelectorAll("section :not(figure *, .kit-foot)").forEach((unit) => {
      const number = lastTextNode(unit.previousSibling);
      if (!number || number.parentElement.localName === lastDigitTag || !/\d$/.test(number.textContent) || !/^[^\s\d]/.test(unit.textContent)) return;
      if (fontSize(unit) > smallerUnitShare * fontSize(number.parentElement)) return;
      const lastDigit = element(lastDigitTag, "", { "letter-spacing": unitGap });
      lastDigit.textContent = number.textContent.slice(-1);
      number.textContent = number.textContent.slice(0, -1);
      number.parentNode.insertBefore(lastDigit, number.nextSibling);
    });
  }

  function backdropChannels(image) {
    for (let parent = image.parentElement; parent; parent = parent.parentElement) {
      const parts = (getComputedStyle(parent).backgroundColor.match(/[\d.]+/g) || []).map(Number);
      if (parts.length >= 3 && (parts.length < 4 || parts[3] > 0)) return parts.slice(0, 3);
    }
    return [255, 255, 255];
  }

  function logoNeedsPlate(logo, image) {
    return !logo.hasTransparency || contrastRatio(logo.ink, backdropChannels(image)) < logoContrastMinimum;
  }

  const logoHeight = 56;
  const logoInset = 48;
  const logoSide = 96;
  const logoCorners = [
    { bottom: logoInset, left: logoSide },
    { bottom: logoInset, right: logoSide },
    { top: logoInset, right: logoSide },
    { top: logoInset, left: logoSide },
  ];

  function logoSlides() {
    const all = slides();
    return all.length > 1 ? [all[0], all[all.length - 1]] : all;
  }

  function drawLogos() {
    const logo = window.deckKitLogo;
    document.querySelectorAll("img[data-logo]").forEach((image) => image.remove());
    if (!logo) return;
    logoSlides().forEach((slide) => {
      const image = document.createElement("img");
      image.classList.add("kit-logo");
      image.setAttribute("src", logo.src);
      image.setAttribute("alt", "");
      image.setAttribute("data-name", "Logo");
      image.style.setProperty("aspect-ratio", String(logo.ratio));
      if (getComputedStyle(slide).position === "static") slide.style.setProperty("position", "relative");
      slide.appendChild(image);
      if (logoNeedsPlate(logo, image)) image.classList.add("kit-plated");
    });
  }

  const drawnMedia = "svg, canvas, table, figure";

  function contentRects(slide, logoImage, media) {
    const rects = [];
    const range = document.createRange();
    const visit = (node) => {
      if (node.nodeType === 3) {
        if (!node.textContent.trim()) return;
        range.selectNodeContents(node);
        rects.push(...Array.from(range.getClientRects()));
        return;
      }
      if (node.nodeType === 1 && !node.matches("aside, .kit-logo")) Array.from(node.childNodes).forEach(visit);
    };
    visit(slide);
    slide.querySelectorAll(media).forEach((element) => {
      if (element !== logoImage && !element.closest("aside") && !element.parentElement.closest("svg")) rects.push(element.getBoundingClientRect());
    });
    return rects.filter((rect) => rect.width > 0 && rect.height > 0);
  }

  function overlaps(first, second) {
    return first.left < second.right && second.left < first.right && first.top < second.bottom && second.top < first.bottom;
  }

  function placeLogo(slide, corner) {
    const image = slide.querySelector("img.kit-logo");
    ["top", "right", "bottom", "left"].forEach((side) => image.style.removeProperty(side));
    image.style.setProperty("position", "absolute");
    image.style.setProperty("height", `${logoHeight}px`);
    Object.entries(corner).forEach(([side, value]) => image.style.setProperty(side, `${value}px`));
    return image;
  }

  async function standsInAClearCorner(slide, media, layOut) {
    for (const corner of logoCorners) {
      const image = placeLogo(slide, corner);
      if (layOut) await layOut(slide);
      const box = image.getBoundingClientRect();
      if (!contentRects(slide, image, media).some((rect) => overlaps(box, rect))) return true;
    }
    return false;
  }

  async function placeLogos(layOut) {
    for (const slide of slides()) {
      const image = slide.querySelector("img.kit-logo");
      if (!image || (await standsInAClearCorner(slide, `img, ${drawnMedia}`, layOut))) continue;
      image.classList.add("kit-plated");
      if (await standsInAClearCorner(slide, drawnMedia, layOut)) continue;
      image.remove();
      if (layOut) await layOut(slide);
    }
  }

  function hexPaint(host, variable) {
    const channels = resolvedChannels(host, `var(${variable})`) || [0, 0, 0];
    return `#${channels.map((channel) => Math.round(channel).toString(16).padStart(2, "0")).join("")}`;
  }

  const placeSelector = "figure[data-drawing]";
  const nodeSizes = ["reading", "item-text", "cell", "note"];
  const nodePadding = { across: 24, down: 16 };
  const nodeLineHeight = 1.25;
  const nodeLines = 3;
  const [narrowestLink, widestNode, tallestNode, tallestRow, shortestLayer] = [64, 360, 150, 230, 110];
  const mostInARow = 6;
  const [returnDrop, returnStep, arrowLength, linkWidth] = [34, 18, 16, 3];
  const wideCharacter = /[\p{Script=Hangul}\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;

  function writtenEms(text) {
    return Array.from(text).reduce((width, character) => width + (wideCharacter.test(character) ? 1 : 0.64), 0);
  }

  function writtenLines(text, roomInEms) {
    const lines = text.split(/\s+/).reduce((rows, word) => {
      const joined = rows.length ? `${rows.at(-1)} ${word}` : word;
      return rows.length && writtenEms(joined) <= roomInEms ? [...rows.slice(0, -1), joined] : [...rows, word];
    }, []);
    return { count: lines.length, widest: Math.max(...lines.map(writtenEms)) };
  }

  function nodeText(slide, names, box) {
    const [width, height] = [box.width - 2 * nodePadding.across, box.height - 2 * nodePadding.down];
    const fits = (size) => names.every((name) => {
      const { count, widest } = writtenLines(name, width / size);
      return widest * size <= width && count <= nodeLines && count * nodeLineHeight * size <= height;
    });
    return nodeSizes.find((name) => fits(settingSize(slide, name))) || nodeSizes.at(-1);
  }

  function linkLayers(names, links) {
    const [layers, returns, open] = [new Map(names.map((name) => [name, 0])), new Set(), new Set()];
    const visit = (name, layer) => {
      layers.set(name, Math.max(layers.get(name), layer));
      open.add(name);
      links.filter(([from]) => from === name).forEach((link) => (open.has(link[1]) ? returns.add(link) : visit(link[1], layer + 1)));
      open.delete(name);
    };
    const starts = names.filter((name) => !links.some(([, to]) => to === name));
    (starts.length ? starts : names.slice(0, 1)).forEach((name) => visit(name, 0));
    return { layers, returns };
  }

  function linkRows(names, links) {
    const { layers, returns } = linkLayers(names, links);
    const rows = Array.from({ length: Math.max(...layers.values()) + 1 }, () => []);
    names.forEach((name) => rows[layers.get(name)].push({ name }));
    const routes = links.filter((link) => !returns.has(link)).map(([from, to]) => {
      const passed = Array.from({ length: layers.get(to) - layers.get(from) - 1 }, (_, index) => ({ from, layer: layers.get(from) + 1 + index }));
      passed.forEach((slot) => rows[slot.layer].push(slot));
      return { from, to, passed };
    });
    rows.slice(1).forEach((slots, index) => {
      const place = (name) => rows[index].findIndex((slot) => slot.name === name || slot.from === name);
      const middle = (slot) => {
        const before = slot.name ? routes.filter(({ to }) => to === slot.name).map(({ from }) => place(from)).filter((found) => found >= 0) : [Math.max(0, place(slot.from))];
        return before.length ? before.reduce((sum, found) => sum + found, 0) / before.length : 0;
      };
      const ordered = slots.map((slot, order) => ({ slot, order, middle: middle(slot) })).sort((first, second) => first.middle - second.middle || first.order - second.order);
      slots.splice(0, slots.length, ...ordered.map(({ slot }) => slot));
    });
    return { rows, routes, returns: links.filter((link) => returns.has(link)) };
  }

  function linkPlan(names, links, size) {
    const { rows, routes, returns } = linkRows(names, links);
    const widest = Math.max(...rows.map((slots) => slots.length));
    const isAcross = size.width / rows.length >= Math.min(200, size.height / widest) || size.height / rows.length < shortestLayer;
    const endsAbove = returns.some(([from]) => rows.at(-1).some((slot) => slot.name === from) && rows.at(-1).at(-1).name !== from);
    const [fullLength, over] = isAcross ? [size.width, size.height] : [size.height, size.width];
    const along = fullLength - (endsAbove ? returnDrop + returnStep * returns.length : 0);
    const room = over - (returns.length ? returnDrop + returnStep * returns.length : 0);
    const gap = Math.max(narrowestLink, along / (rows.length * 4));
    const cell = Math.min(isAcross ? tallestRow : widestNode + 40, room / widest);
    const node = { along: Math.min(isAcross ? widestNode : tallestNode, (along - gap * (rows.length - 1)) / rows.length), over: Math.min(isAcross ? tallestNode : widestNode, cell - 28) };
    const step = rows.length > 1 ? (along - node.along) / (rows.length - 1) : 0;
    const places = new Map();
    rows.forEach((slots, layer) => slots.forEach((slot, index) => places.set(slot.name || slot, { start: layer * step, end: layer * step + node.along, over: room / 2 + (index - (slots.length - 1) / 2) * cell, isLowest: index === slots.length - 1 })));
    return { isAcross, node, places, routes, returns, lowest: room / 2 + ((widest - 1) / 2) * cell + node.over / 2 };
  }

  function foldedChain(names, links, size) {
    const { rows, returns } = linkRows(names, links);
    if (returns.length || rows.length <= mostInARow || rows.some((slots) => slots.length > 1)) return null;
    const columns = Math.ceil(rows.length / 2);
    const gap = Math.max(narrowestLink, size.width / (columns * 4));
    const node = { along: Math.min(widestNode, (size.width - gap * (columns - 1)) / columns), over: Math.min(tallestNode, (size.height - narrowestLink) / 2) };
    const step = (size.width - node.along) / (columns - 1);
    const drop = Math.min(node.over + narrowestLink * 1.5, size.height - node.over);
    const places = new Map(rows.map(([{ name }], index) => {
      const [row, column] = index < columns ? [0, index] : [1, 2 * columns - 1 - index];
      return [name, { start: column * step, end: column * step + node.along, over: size.height / 2 + (row - 0.5) * drop, row }];
    }));
    return { isAcross: true, node, places, lines: links.map(([from, to]) => chainLine(from, to, places, node)) };
  }

  function chainLine(from, to, places, node) {
    const [source, target] = [places.get(from), places.get(to)];
    const line = { from, to, isDirect: true };
    if (source.row !== target.row) {
      const middle = (source.start + source.end) / 2;
      return { ...line, sides: ["bottom", "top"], points: [[middle, source.over + node.over / 2], [middle, target.over - node.over / 2]] };
    }
    return source.row === 0
      ? { ...line, sides: ["right", "left"], points: [[source.end, source.over], [target.start, target.over]] }
      : { ...line, sides: ["left", "right"], points: [[source.start, source.over], [target.end, target.over]] };
  }

  function elbow(points) {
    return points.slice(1).reduce((path, [along, over], index) => {
      const [fromAlong, fromOver] = points[index];
      const turn = (fromAlong + along) / 2;
      return fromOver === over ? [...path, [along, over]] : [...path, [turn, fromOver], [turn, over], [along, over]];
    }, [points[0]]);
  }

  function linkLines({ isAcross, node, places, routes, returns, lowest }) {
    const sides = isAcross ? ["right", "left"] : ["bottom", "top"];
    const forward = routes.map(({ from, to, passed }) => {
      const [source, target] = [places.get(from), places.get(to)];
      const through = passed.flatMap((slot) => [[places.get(slot).start, places.get(slot).over], [places.get(slot).end, places.get(slot).over]]);
      return { from, to, sides, isDirect: !passed.length, points: elbow([[source.end, source.over], ...through, [target.start, target.over]]) };
    });
    const back = returns.map(([from, to], index) => {
      const [source, target, drop, aside] = [places.get(from), places.get(to), lowest + returnDrop + returnStep * index, (returnDrop + returnStep * index) / 2];
      const leaving = source.isLowest ? [[(source.start + source.end) / 2, source.over + node.over / 2]] : [[source.end, source.over], [source.end + aside, source.over]];
      const reaching = target.isLowest ? [[(target.start + target.end) / 2, target.over + node.over / 2]] : [[target.start - aside, target.over], [target.start, target.over]];
      return { from, to, isDirect: false, points: [...leaving, [leaving.at(-1)[0], drop], [reaching[0][0], drop], ...reaching] };
    });
    return [...forward, ...back];
  }

  function arrowHead([fromX, fromY], [x, y]) {
    const length = Math.hypot(x - fromX, y - fromY) || 1;
    const [across, down] = [(x - fromX) / length, (y - fromY) / length];
    const [baseX, baseY] = [x - across * arrowLength, y - down * arrowLength];
    const side = arrowLength / 2;
    return [[x, y], [baseX - down * side, baseY + across * side], [baseX + down * side, baseY - across * side]];
  }

  const pointText = (points) => points.map((point) => point.map((value) => Math.round(value * 10) / 10).join(",")).join(" ");

  function linkLayer(size, shapes) {
    const layer = svgElement("svg", { viewBox: `0 0 ${size.width} ${size.height}`, "data-native-connectors": "" });
    Object.entries({ position: "absolute", left: "0px", top: "0px", width: `${size.width}px`, height: `${size.height}px`, color: "var(--ink)" }).forEach(([name, value]) => layer.style.setProperty(name, value));
    shapes.forEach((shape) => layer.appendChild(shape));
    return layer;
  }

  function linkShapes(points, color) {
    const head = arrowHead(points.at(-2), points.at(-1));
    const shaft = [...points.slice(0, -1), [(head[1][0] + head[2][0]) / 2, (head[1][1] + head[2][1]) / 2]];
    return [
      svgElement("polyline", { points: pointText(shaft), fill: "none", stroke: color, "stroke-width": linkWidth, "stroke-linejoin": "round", "stroke-linecap": "round" }),
      svgElement("polygon", { points: pointText(head), fill: color }),
    ];
  }

  function linkConnectors({ from, to, sides, isDirect, points }, origin, nodes) {
    const places = points.map(([x, y]) => ({ x: origin.x + x, y: origin.y + y }));
    if (isDirect) {
      return [{ start: places[0], end: places.at(-1), sides, elbow: places.length > 2, arrow: "end", widthPx: linkWidth, from: nodes.get(from), to: nodes.get(to) }];
    }
    return places.slice(1).map((end, index) => ({ start: places[index], end, elbow: false, arrow: index === places.length - 2 ? "end" : "none", widthPx: linkWidth }));
  }

  function originOn(slide, figure) {
    const [page, own] = [slide.getBoundingClientRect(), figure.getBoundingClientRect()];
    return { x: own.left - page.left, y: own.top - page.top };
  }

  function placedPart(className, box, text) {
    const part = element("div", className, Object.fromEntries(Object.entries(box).map(([name, value]) => [name, `${Math.round(value * 10) / 10}px`])));
    part.textContent = text;
    return part;
  }

  function drawLinks(slide, figure, size) {
    const links = JSON.parse(figure.getAttribute("data-links"));
    const names = Array.from(new Set(links.flat()));
    const plan = foldedChain(names, links, size) || linkPlan(names, links, size);
    const turned = ([along, over]) => (plan.isAcross ? [along, over] : [over, along]);
    const lines = (plan.lines || linkLines(plan)).map((line) => ({ ...line, points: line.points.map(turned) }));
    const layer = linkLayer(size, lines.flatMap(({ points }) => linkShapes(points, hexPaint(figure, "--ink"))));
    figure.appendChild(layer);
    const [width, height] = turned([plan.node.along, plan.node.over]);
    const textSize = nodeText(slide, names, { width, height });
    const nodes = new Map(names.map((name) => {
      const place = plan.places.get(name);
      const [left, top] = turned([place.start, place.over - plan.node.over / 2]);
      const node = placedPart(`kit-node${name === figure.getAttribute("data-accent") ? " fill" : ""}`, { left, top, width, height }, "");
      const written = element("span", "", { "font-size": `var(--${textSize})` });
      written.textContent = name;
      node.appendChild(written);
      figure.appendChild(node);
      return [name, node];
    }));
    const origin = originOn(slide, figure);
    layer.nativeConnectors = lines.flatMap((line) => linkConnectors(line, origin, nodes));
  }

  const markGap = 24;
  const markLevels = [-1, 1, -2, 2];
  const markInset = 16;

  const markSizes = [["item-head", "item-text"], ["reading", "cell"], ["item-text", "note"]];

  function placedMarks(figure, size, [labelSize, valueSize]) {
    const marks = JSON.parse(figure.getAttribute("data-positions")).map(({ label, at, shown }) => ({ label, value: shown, place: Number(String(at).replace(/,/g, "").replace("−", "-")) })).sort((first, second) => first.place - second.place);
    const [first, last] = [marks[0].place, marks.at(-1).place];
    const taken = new Map(markLevels.map((level) => [level, -Infinity]));
    return marks.map((mark) => {
      const x = markInset + ((mark.place - first) / (last - first)) * (size.width - 2 * markInset);
      const width = Math.min(size.width / 2, Math.ceil(Math.max(writtenEms(mark.label) * labelSize, writtenEms(mark.value) * valueSize)));
      const left = Math.min(Math.max(x - width / 2, 0), size.width - width);
      const level = markLevels.find((candidate) => taken.get(candidate) + markGap <= left) || markLevels.at(-1);
      taken.set(level, left + width);
      return { ...mark, x, left, width, level };
    });
  }

  function largestMarks(slide, figure, size) {
    const tried = markSizes.map((names) => ({ names, marks: placedMarks(figure, size, names.map((name) => settingSize(slide, name))) }));
    return tried.find(({ marks }) => marks.every(({ level }) => level === markLevels[0])) || tried.at(-1);
  }

  function drawPositions(slide, figure, size) {
    const accent = figure.getAttribute("data-accent");
    const { names, marks } = largestMarks(slide, figure, size);
    const [labelHeight, valueHeight] = [settingSize(slide, names[0]) * 1.3, settingSize(slide, names[1]) * 1.45];
    const middle = size.height / 2;
    const reach = (level) => 36 + (Math.abs(level) - 1) * (labelHeight + valueHeight + markGap);
    const leaders = marks.map(({ x, level }) => placedPart("kit-leader", { left: x - 1, top: level < 0 ? middle - reach(level) : middle, width: 2, height: reach(level) }, ""));
    const dots = marks.map(({ x, label }) => {
      const radius = label === accent ? 15 : 10;
      return placedPart(`kit-place${label === accent ? " accented" : ""}`, { left: x - radius, top: middle - radius, width: 2 * radius, height: 2 * radius }, "");
    });
    figure.append(...leaders, placedPart("kit-axis", { left: markInset, top: middle - 2, width: size.width - 2 * markInset, height: 4 }, ""), ...dots);
    marks.forEach(({ label, value, left, width, level }) => {
      const top = level < 0 ? middle - reach(level) - labelHeight - valueHeight : middle + reach(level);
      const written = [placedPart(`kit-mark${label === accent ? " accent-text" : ""}`, { left, top, width, height: labelHeight }, label), placedPart("kit-mark kit-mark-value", { left, top: top + labelHeight, width, height: valueHeight }, value)];
      written.forEach((part, index) => part.style.setProperty("font-size", `var(--${names[index]})`));
      figure.append(...written);
    });
  }

  const cutRamp = { lightest: 0.14, darkest: 0.56 };
  const thinnestShares = [0.45, 0.6, 0.75, 0.9];
  const [ringTop, ringFoot, textStart, shapeShare, shapeGap] = [0.9, 0.75, 0.46, 0.36, 3];
  const [leaderInset, leaderStep, leaderApart, leastBend, leaderWidth, leaderAside, tightTextGap, wideTextGap, layerDot] = [10, 18, 14, 10, 2, 24, 14, 26, 12];

  function mixedChannels(first, second, share) {
    return first.map((channel, place) => Math.round(channel + (second[place] - channel) * share));
  }

  function layerFills(figure, layers, isRound) {
    const [paper, ink, accent] = ["--paper", "--ink", "--accent"].map((name) => resolvedChannels(figure, `var(${name})`));
    const share = (place) => cutRamp.lightest + ((cutRamp.darkest - cutRamp.lightest) * place) / (layers.length - 1);
    const ramp = layers.map((_, place) => mixedChannels(paper, ink, share(place)));
    const [inward, outward] = [ramp, [...ramp].reverse()].map((tones) => tones.map((tone, place) => (layers[place].head === figure.getAttribute("data-accent") ? accent : tone)));
    const nearest = (tones) => Math.min(...tones.slice(1).map((tone, place) => contrastRatio(tone, tones[place])));
    return (isRound || nearest(inward) >= nearest(outward) ? inward : outward).map((tone) => `rgb(${tone.join(", ")})`);
  }

  function layerDepths(layers, length, thinnestShare) {
    const sizes = layers.map(({ size }) => size ?? 1);
    const thinnest = (length / layers.length) * thinnestShare;
    return sizes.map((size) => thinnest + ((length - thinnest * layers.length) * size) / sumOf(sizes));
  }

  function stackedCut(depths, width) {
    const tops = depths.map((_, place) => sumOf(depths.slice(0, place)));
    return depths.map((depth, place) => ({
      box: { left: 0, top: tops[place], width, height: depth - (place < depths.length - 1 ? shapeGap : 0) },
      reach: { low: tops[place] + leaderInset, high: tops[place] + depth - shapeGap - leaderInset },
      desired: tops[place] + depth / 2,
      startAt: () => width,
    }));
  }

  function roundCut(depths, middle) {
    const outer = depths.map((_, place) => sumOf(depths.slice(place)));
    const acrossAt = (radius, over) => Math.sqrt(Math.max(0, radius ** 2 - over ** 2));
    return depths.map((_, place) => ({
      box: { left: outer[0] - outer[place], top: middle - outer[place], width: 2 * outer[place], height: 2 * outer[place] },
      reach: { low: middle - outer[place] * ringTop, high: middle + outer[place] * ringFoot },
      desired: middle + outer[place] * (((ringTop + ringFoot) * place) / (depths.length - 1) - ringTop),
      startAt: (y) => outer[0] + (acrossAt(outer[place], y - middle) + acrossAt(outer[place + 1] ?? 0, y - middle)) / 2,
    }));
  }

  function besideTheirLayers(cuts, texts, limit) {
    const gap = Math.min(wideTextGap, (limit - sumOf(texts.map((text) => text.height))) / (texts.length - 1));
    const tops = cuts.reduce((placed, { reach }, place) => [...placed, Math.max(0, reach.low - texts[place].anchor, place ? placed[place - 1] + texts[place - 1].height + gap : 0)], []);
    const floorOf = (place) => (place === tops.length - 1 ? limit : tops[place + 1] - gap) - texts[place].height;
    for (let place = tops.length - 1; place >= 0; place -= 1) {
      tops[place] = Math.min(floorOf(place), Math.max(tops[place], cuts[place].desired - texts[place].anchor));
    }
    return tops;
  }

  function leaderStarts(cuts, anchors) {
    return anchors.reduceRight((starts, anchor, place) => {
      const { low, high } = cuts[place].reach;
      return [Math.min(Math.max(anchor, low), high, (starts[0] ?? Infinity) - leaderApart), ...starts];
    }, []);
  }

  function bentLeaders({ starts, anchors }) {
    return starts.map((start, place) => ({ place, isDown: anchors[place] > start })).filter(({ place }) => Math.abs(anchors[place] - starts[place]) >= 1);
  }

  function alignedLayers(shares, cutInto, texts, limit) {
    const tried = shares.map((share) => {
      const cuts = cutInto(share);
      const tops = besideTheirLayers(cuts, texts, limit);
      const starts = leaderStarts(cuts, tops.map((top, place) => top + texts[place].anchor));
      const settled = tops.map((top, place) => (Math.abs(top + texts[place].anchor - starts[place]) < leastBend ? starts[place] - texts[place].anchor : top));
      const missed = tops.filter((top, place) => Math.abs(top + texts[place].anchor - starts[place]) >= 1).length;
      return { cuts, tops: settled, anchors: settled.map((top, place) => top + texts[place].anchor), starts, missed };
    });
    return tried.reduce((best, next) => (next.missed < best.missed ? next : best));
  }

  function leaderTurns(aligned, from, to) {
    const bends = bentLeaders(aligned);
    const ordered = [...bends.filter(({ isDown }) => !isDown), ...bends.filter(({ isDown }) => isDown).reverse()];
    const step = Math.min(leaderStep, (to - from) / ordered.length);
    return new Map(ordered.map(({ place }, order) => [place, from + order * step]));
  }

  function writtenLayer({ head, text, shown }, isAccented, box) {
    const part = element("div", `kit-layer-text${isAccented ? " accented" : ""}`, { left: `${box.left}px`, top: "0px", width: `${box.width}px` });
    const [line, name] = [element("div", "kit-layer-head", {}), element("h3", "item-head", {})];
    name.textContent = head;
    line.appendChild(name);
    [[line, "kit-layer-size", shown], [part, "item-text", text]].filter(([, , said]) => said).forEach(([holder, className, said]) => {
      const written = element("p", className, {});
      written.textContent = said;
      holder.appendChild(written);
    });
    part.insertBefore(line, part.firstChild);
    return part;
  }

  function leaderLine([fromX, fromY], turn, [toX, toY]) {
    return turn === undefined ? [[fromX, toY], [toX, toY]] : [[fromX, fromY], [turn, fromY], [turn, toY], [toX, toY]];
  }

  async function drawLayers(slide, figure, size, layOut) {
    const layers = JSON.parse(figure.getAttribute("data-layers"));
    const accent = figure.getAttribute("data-accent");
    const isRound = figure.getAttribute("data-cut") === "round";
    const left = size.width * textStart;
    const texts = layers.map((layer) => writtenLayer(layer, layer.head === accent, { left, width: size.width - left }));
    figure.append(...texts);
    if (layOut) await layOut(slide);
    const measured = texts.map((text) => ({ height: boxSize(text).height, anchor: boxSize(text.firstChild).height / 2 }));
    const height = Math.max(size.height, sumOf(measured.map((text) => text.height)) + tightTextGap * (layers.length - 1));
    figure.style.setProperty("min-height", `${Math.ceil(height)}px`);
    const radius = Math.min(height / 2, (left * 0.84) / 2);
    const cutInto = (share) => (isRound ? roundCut(layerDepths(layers, radius, share), height / 2) : stackedCut(layerDepths(layers, height, share), size.width * shapeShare));
    const aligned = alignedLayers(isRound ? thinnestShares.slice(0, 1) : thinnestShares, cutInto, measured, height);
    const { cuts, tops, anchors, starts } = aligned;
    const turns = leaderTurns(aligned, (isRound ? 2 * radius : size.width * shapeShare) + leaderAside, left - leaderAside);
    const lines = starts.map((start, place) => leaderLine([cuts[place].startAt(start) + (isRound ? layerDot / 2 : 0), start], turns.get(place), [left - leaderAside, anchors[place]]));
    const fills = layerFills(figure, layers, isRound);
    const shapes = cuts.map(({ box }, place) => {
      const shape = placedPart(`kit-layer${isRound ? " kit-ring" : ""}`, box, "");
      shape.style.setProperty("background", fills[place]);
      return shape;
    });
    const layer = linkLayer({ width: size.width, height }, lines.map((points) => svgElement("polyline", { points: pointText(points), fill: "none", stroke: hexPaint(figure, "--ink"), "stroke-width": leaderWidth })));
    const dots = isRound ? lines.map(([[x, y]]) => placedPart("kit-layer-dot", { left: x - layerDot, top: y - layerDot / 2, width: layerDot, height: layerDot }, "")) : [];
    texts.forEach((text, place) => text.style.setProperty("top", `${Math.round(tops[place])}px`));
    shapes.forEach((shape) => figure.insertBefore(shape, texts[0]));
    figure.insertBefore(layer, texts[0]);
    dots.forEach((dot) => figure.insertBefore(dot, texts[0]));
    const origin = originOn(slide, figure);
    const placed = ([x, y]) => ({ x: origin.x + x, y: origin.y + y });
    layer.nativeConnectors = lines.flatMap((points) => points.slice(1).map((end, place) => ({ start: placed(points[place]), end: placed(end), elbow: false, arrow: "none", widthPx: leaderWidth })));
  }

  const drawingForms = { "data-links": drawLinks, "data-positions": drawPositions, "data-layers": drawLayers };

  async function settleDiagrams(slide, layOut) {
    const figures = Array.from(slide.querySelectorAll(placeSelector));
    if (!figures.length) return;
    figures.forEach((figure) => figure.replaceChildren());
    if (layOut) await layOut(slide);
    for (const { figure, size } of figures.map((figure) => ({ figure, size: boxSize(figure) })).filter(({ size }) => size.width && size.height)) {
      const form = Object.keys(drawingForms).find((name) => figure.hasAttribute(name));
      await drawingForms[form](slide, figure, size, layOut);
    }
    if (layOut) await layOut(slide);
  }

  async function alignMoments(slide, layOut) {
    const lists = Array.from(slide.querySelectorAll(".step-rows, .step-stacked"));
    if (!lists.length) return;
    lists.forEach((list) => list.style.removeProperty("--when-width"));
    if (layOut) await layOut(slide);
    lists.forEach((list) => list.style.setProperty("--when-width", `${Math.ceil(Math.max(...Array.from(list.querySelectorAll(".when")).map(drawnWidth)))}px`));
    if (layOut) await layOut(slide);
  }

  async function render(layOut) {
    if (!document.body.getAttribute("data-kit-prepared")) {
      document.body.setAttribute("data-kit-prepared", "true");
      drawLogos();
      document.querySelectorAll("section figure[data-chart]").forEach(renderChart);
      raiseSmallShares();
      spaceDigits();
      separateUnits();
    }
    for (const slide of slides()) {
      await alignMoments(slide, layOut);
      await fitHeadColumns(slide, layOut);
      await balanceHeadings(slide, layOut);
      await fitTableColumns(slide, layOut);
      await dropLabelsTallerThanTheirSegment(slide, layOut);
      await fitBarLabels(slide, layOut);
      await fitColumnLabels(slide, layOut);
      await fitLineEnds(slide, layOut);
      await squareRings(slide, layOut);
      await fitDonutCenters(slide, layOut);
      await settleDiagrams(slide, layOut);
    }
    await placeLogos(layOut);
  }

  async function renderWhenFontsLoad() {
    if (document.fonts) await document.fonts.ready;
    await render();
  }

  function start() {
    window.deckKit.ready = renderWhenFontsLoad();
  }

  window.deckKit = { render, ready: null };
  window.renderHook = render;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
