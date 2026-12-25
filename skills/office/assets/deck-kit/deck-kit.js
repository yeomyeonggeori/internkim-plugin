(() => {
  const svgNamespace = "http://www.w3.org/2000/svg";
  const barScaleShare = 0.84;
  const barBandFill = 0.6;
  const clusterBandFill = 0.72;
  const clusterGapShare = 0.12;
  const groupedNumberPattern = /^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$/;
  const twoAxisTypes = new Set(["combo", "scatter"]);
  const faintAxisTypes = new Set(["line", "area"]);
  const separateAxisRatio = 4;
  const donutCenterWidthShare = 0.5;
  const smallerUnitShare = 0.75;
  const unitGap = "0.07em";
  const lastDigitTag = "kit-last-digit";
  const textNodeType = 3;
  const belowLabelShare = 0.12;
  const insideLabelSeries = 3;
  const insideLabelInks = ["var(--on-accent)", "var(--ink)", "var(--paper)"];
  const seriesInks = [2, 3, 4, 5, 6, 7, 8].map((place) => `var(--series-${place})`);
  const restInk = "var(--accent-soft)";
  const labelSizes = ["table", "small"];
  const endLabelGap = 20;
  const barLabelShare = 1 - barScaleShare;
  const displayLines = 3;
  const displayStep = 0.88;
  const footedTypes = new Set(["content", "data"]);
  const filledTypes = new Set([...footedTypes, "closing"]);
  const numberCell = /^[\p{Sc}+\-−±]?\s?(?:\d[\d,.]*\s?[조억만]\s?)*\d[\d,.]*\s?\D{0,8}$/u;
  const scatterLabelSwitchShare = 70;
  const edgeTickClasses = { 0: "kit-from-start", 100: "kit-from-end" };
  const tickIntervals = 4;
  const roundStepMultiples = [1, 2, 5, 10];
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
  function parseList(text) {
    const separator = /,\s/.test(text || "") ? /,\s+/ : /,/;
    return (text || "").split(separator).map((value) => value.trim()).filter((value) => value !== "");
  }

  function parseNumber(text) {
    const compact = String(text).replace(/\s/g, "").replace("−", "-");
    return Number(groupedNumberPattern.test(compact) ? compact.replace(/,/g, "") : compact);
  }

  function chartData(figure) {
    const labels = parseList(figure.getAttribute("data-labels"));
    const seriesText = figure.getAttribute("data-series");
    if (seriesText) {
      const series = seriesText.split(";").map((part) => part.trim()).filter(Boolean).map((part) => {
        const separator = part.indexOf(":");
        return { name: part.slice(0, separator).trim(), values: parseList(part.slice(separator + 1)).map(parseNumber) };
      });
      return { labels, series };
    }
    return { labels, series: [{ name: figure.getAttribute("data-name") || "", values: parseList(figure.getAttribute("data-values")).map(parseNumber) }] };
  }

  function decimalsOf(series) {
    return Math.min(2, Math.max(0, ...series.flatMap((item) => item.values).map((value) => (String(value).split(".")[1] || "").length)));
  }

  function axisOf(type, seriesIndex, seriesCount) {
    if (type === "combo") return seriesIndex === seriesCount - 1 ? 1 : 0;
    if (type === "scatter") return seriesIndex;
    return 0;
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

  function axisUnits(figure, type) {
    const text = figure.getAttribute("data-unit") || "";
    if (!twoAxisTypes.has(type)) return [unitParts(text), unitParts(text)];
    const units = text.split(",").map(unitParts);
    return [units[0], units.length > 1 ? units[1] : units[0]];
  }

  function withUnit(text, parts) {
    return parts.prefix + text + parts.unit;
  }

  function seriesFormats(figure, type, series) {
    const units = axisUnits(figure, type);
    const axes = series.map((_, index) => axisOf(type, index, series.length));
    const decimals = [0, 1].map((axis) => decimalsOf(series.filter((_, index) => axes[index] === axis)));
    return axes.map((axis) => {
      const formatter = new Intl.NumberFormat(locale(), { maximumFractionDigits: decimals[axis], minimumFractionDigits: decimals[axis] });
      return { ...units[axis], decimals: decimals[axis], format: (value) => withUnit(formatter.format(value), units[axis]) };
    });
  }

  function seriesColors(count, lead = 0) {
    const others = Array.from({ length: count }, (_, index) => seriesInks[index % seriesInks.length]);
    return [...others.slice(0, lead), "var(--series-1)", ...others.slice(lead)].slice(0, count);
  }

  function leadSeries(figure, series) {
    return Math.max(0, series.findIndex((item) => item.name && item.name === highlighted(figure)));
  }

  function chartColors(figure, series) {
    return seriesColors(series.length, leadSeries(figure, series));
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

  function highlighted(figure) {
    return figure.getAttribute("data-highlight");
  }

  function isMuted(figure, data, label) {
    return data.series.length === 1 && Boolean(highlighted(figure)) && label !== highlighted(figure);
  }

  function barColor(figure, data, seriesIndex, label, colors) {
    if (isMuted(figure, data, label)) return restInk;
    return colors[seriesIndex];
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

  function barsPerGroup(seriesCount, stacks) {
    return stacks ? 1 : seriesCount;
  }

  function bandFill(barCount) {
    return barCount > 1 ? clusterBandFill : barBandFill;
  }

  function barShareOfSlot(barCount) {
    return barCount > 1 ? 1 - clusterGapShare : 1;
  }

  function lineStartsAtZero(figure) {
    return figure.getAttribute("data-zero") === "true";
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

  function addCategory(categories, label, left) {
    const categoryLabel = element("span", "kit-category", { left: percent(left) });
    categoryLabel.textContent = label;
    categories.appendChild(categoryLabel);
    return categoryLabel;
  }

  function columnRange(data, mode, totals) {
    if (mode === "percent") return scaledRange(0, 100);
    if (mode === "stacked") return niceRange(totals, true);
    return niceRange(data.series.flatMap((item) => item.values), true);
  }

  function renderColumns(figure, data, chart, formats, mode, fixedRange) {
    const { area, categories } = categoryAxis(chart, "");
    const colors = chartColors(figure, data.series);
    const stacks = mode === "stacked" || mode === "percent";
    const totals = data.labels.map((_, category) => data.series.reduce((sum, item) => sum + Math.max(0, item.values[category]), 0));
    const range = fixedRange || columnRange(data, mode, totals);
    const top = (value) => (1 - range.share(value)) * 100;
    const zero = top(0);
    const slot = 100 / data.labels.length;
    const bars = barsPerGroup(data.series.length, stacks);
    const group = slot * bandFill(bars);
    const barWidth = group / bars;
    const drawnShare = barShareOfSlot(bars);
    const labels = [];
    data.labels.forEach((label, category) => {
      const center = slot * category + slot / 2;
      const left = center - group / 2;
      if (stacks) {
        let stackTop = zero;
        data.series.forEach((item, seriesIndex) => {
          const value = Math.max(0, item.values[category]);
          const height = zero - top(mode === "percent" ? (value / (totals[category] || 1)) * 100 : value);
          stackTop -= height;
          area.appendChild(element("div", "kit-segment", { left: percent(left), top: percent(stackTop), width: percent(barWidth), height: percent(height), background: colors[seriesIndex] }));
          if (height >= 7 && seriesIndex < insideLabelSeries) {
            labels.push(valueLabel(formats[seriesIndex].format(value), "kit-inside", { left: percent(center), top: percent(stackTop + height / 2), color: insideLabelInk(figure, colors[seriesIndex]) }, { series: seriesIndex, index: category }));
          }
        });
        if (mode === "stacked") labels.push(valueLabel(formats[0].format(totals[category]), "", { left: percent(center), top: percent(stackTop) }));
      } else {
        data.series.forEach((item, seriesIndex) => {
          const value = item.values[category];
          const barLeft = left + seriesIndex * barWidth;
          const barTop = Math.min(top(value), zero);
          const height = Math.max(0.3, Math.abs(zero - top(value)));
          const negative = value < 0 ? " kit-negative" : "";
          area.appendChild(element("div", `kit-bar${negative}`, { left: percent(barLeft + (barWidth * (1 - drawnShare)) / 2), top: percent(barTop), width: percent(barWidth * drawnShare), height: percent(height), background: barColor(figure, data, seriesIndex, label, colors) }));
          const muted = isMuted(figure, data, label) ? " kit-muted" : "";
          labels.push(valueLabel(formats[seriesIndex].format(value), `${value < 0 ? "kit-below" : ""}${muted}`, { left: percent(barLeft + barWidth / 2), top: percent(value < 0 ? barTop + height : barTop) }, { series: seriesIndex, index: category }));
        });
      }
      addSlottedCategory(categories, label);
    });
    area.appendChild(element("div", "kit-baseline", { top: percent(zero) }));
    labels.forEach((label) => area.appendChild(label));
    if (mode !== "percent") chart.primaryRange = range;
    return { area, xOf: (index) => slot * index + slot / 2, range };
  }

  function renderBars(figure, data, chart, formats) {
    const rows = element("div", "kit-bar-rows");
    chart.appendChild(rows);
    const colors = chartColors(figure, data.series);
    const range = niceRange(data.series.flatMap((item) => item.values), true);
    const slot = 100 / data.labels.length;
    const bars = barsPerGroup(data.series.length, false);
    const group = slot * bandFill(bars);
    const barHeight = group / bars;
    const drawnShare = barShareOfSlot(bars);
    const position = (value) => range.share(value) * 100 * barScaleShare;
    const zero = position(0);
    const labels = element("div", "kit-bar-labels");
    const area = element("div", "kit-bar-area");
    rows.append(labels, area);
    data.labels.forEach((label, category) => {
      const center = slot * category + slot / 2;
      const categoryLabel = element("span", "kit-category kit-row", { top: percent(center) });
      categoryLabel.textContent = label;
      labels.appendChild(categoryLabel);
      data.series.forEach((item, seriesIndex) => {
        const value = item.values[category];
        const barTop = center - group / 2 + seriesIndex * barHeight;
        const left = Math.min(position(value), zero);
        const width = Math.max(0.3, Math.abs(position(value) - zero));
        const negative = value < 0 ? " kit-negative" : "";
        area.appendChild(element("div", `kit-bar kit-horizontal${negative}`, { left: percent(left), top: percent(barTop + (barHeight * (1 - drawnShare)) / 2), width: percent(width), height: percent(barHeight * drawnShare), background: barColor(figure, data, seriesIndex, label, colors) }));
        const muted = isMuted(figure, data, label) ? " kit-muted" : "";
        area.appendChild(valueLabel(formats[seriesIndex].format(value), `${value < 0 ? "kit-start" : "kit-end"}${muted}`, { left: percent(value < 0 ? left : left + width), top: percent(barTop + barHeight / 2) }, { series: seriesIndex, index: category }));
      });
    });
    area.appendChild(element("div", "kit-baseline kit-vertical", { left: percent(zero) }));
    chart.primaryRange = scaledRange(range.minimum, range.minimum + (range.maximum - range.minimum) / barScaleShare);
  }

  function lineX(count) {
    return (index) => ((index + 0.5) * 100) / count;
  }

  function polylineLayer(color, points, filled) {
    const outline = points.map((point) => point.join(",")).join(" ");
    const shapes = [svgElement("polyline", { points: outline, fill: "none", stroke: "currentColor", "stroke-width": 5, "stroke-linejoin": "round", "stroke-linecap": "round", "vector-effect": "non-scaling-stroke" })];
    if (filled) shapes.unshift(svgElement("path", { d: `M${points[0][0]},1000 L${outline.split(" ").join(" L")} L${points[points.length - 1][0]},1000 Z`, fill: "currentColor", "fill-opacity": 0.1 }));
    return svgLayer(color, "0 0 1000 1000", "none", shapes);
  }

  function addDots(area, values, color, position) {
    values.forEach((value, index) => {
      const isLast = index === values.length - 1;
      const point = position(index, value);
      area.appendChild(element("i", `kit-dot${isLast ? " kit-last" : ""}`, { left: percent(point.x), top: percent(point.y), "border-color": color, background: isLast ? color : "var(--paper)" }));
    });
  }

  function lineLabels(values, seriesIndex, format, position, labelEveryPoint, isBelow, inkOver = () => null) {
    return values.flatMap((value, index) => {
      const isLast = index === values.length - 1;
      if (!labelEveryPoint && !isLast) return [];
      const point = position(index, value);
      const below = isBelow(index, value);
      const slope = isLast ? 0 : Math.sign(values[index + 1] - value);
      const aside = slope > 0 ? " kit-rising" : slope < 0 ? " kit-falling" : "";
      const ink = inkOver(index, point.y);
      const placement = { left: percent(point.x), top: percent(point.y), ...(ink ? { color: ink } : {}) };
      return [valueLabel(format(value), `${below ? "kit-below" : aside}${isLast || ink ? "" : " kit-muted"}`, placement, { series: seriesIndex, index, position: below ? "b" : "t" })];
    });
  }

  function endLabels(series, formats, position) {
    return series.map(({ values }, seriesIndex) => {
      const last = values.length - 1;
      const point = position(last, values[last]);
      return valueLabel(formats[seriesIndex].format(values[last]), "kit-line-end", { left: percent(point.x), top: percent(point.y) }, { series: seriesIndex, index: last, position: "r" });
    });
  }

  function columnInkOver(figure, columns, columnScale, colors) {
    const top = (value) => (1 - columnScale.share(value)) * 100;
    return (index, y) => {
      const covering = columns.series.findIndex((item) => {
        const [upper, lower] = [top(Math.max(0, item.values[index])), top(Math.min(0, item.values[index]))];
        return upper < y && y < lower;
      });
      return covering < 0 ? null : insideLabelInk(figure, colors[covering]);
    };
  }

  function renderLine(figure, data, chart, formats) {
    const { area, categories } = categoryAxis(chart, "kit-line-area");
    const colors = chartColors(figure, data.series);
    const range = niceRange(data.series.flatMap((item) => item.values), lineStartsAtZero(figure));
    const xOf = lineX(data.labels.length);
    const position = (index, value) => ({ x: xOf(index), y: (1 - range.share(value)) * 100 });
    data.series.forEach((item, seriesIndex) => {
      const points = item.values.map((value, index) => [position(index, value).x * 10, position(index, value).y * 10]);
      area.appendChild(polylineLayer(colors[seriesIndex], points, data.series.length === 1));
    });
    data.series.forEach((item, seriesIndex) => addDots(area, item.values, colors[seriesIndex], position));
    endLabels(data.series, formats, position).forEach((label) => area.appendChild(label));
    chart.primaryRange = range;
    data.labels.forEach((label) => addSlottedCategory(categories, label));
    area.appendChild(element("div", "kit-baseline kit-faint", { top: "100%" }));
  }

  function renderArea(figure, data, chart, formats) {
    const { area, categories } = categoryAxis(chart, "kit-line-area");
    const colors = chartColors(figure, data.series);
    const totals = data.labels.map((_, index) => data.series.reduce((sum, item) => sum + Math.max(0, item.values[index]), 0));
    const range = niceRange(totals, true);
    const xOf = lineX(data.labels.length);
    const yOf = (value) => (1 - range.share(value)) * 100;
    let floor = data.labels.map(() => 0);
    const labels = [];
    data.series.forEach((item, seriesIndex) => {
      const ceiling = floor.map((below, index) => below + Math.max(0, item.values[index]));
      const upper = ceiling.map((value, index) => `${xOf(index) * 10},${yOf(value) * 10}`);
      const lower = floor.map((value, index) => `${xOf(index) * 10},${yOf(value) * 10}`).reverse();
      area.appendChild(svgLayer(colors[seriesIndex], "0 0 1000 1000", "none", [svgElement("path", { d: `M${upper.join(" L")} L${lower.join(" L")} Z`, fill: "currentColor" })]));
      const last = data.labels.length - 1;
      const height = yOf(floor[last]) - yOf(ceiling[last]);
      if (height >= 7 && seriesIndex < insideLabelSeries) {
        labels.push(valueLabel(formats[seriesIndex].format(item.values[last]), "kit-inside kit-before", { left: percent(xOf(last)), top: percent(yOf(ceiling[last]) + height / 2), color: insideLabelInk(figure, colors[seriesIndex]) }, { series: seriesIndex, index: last }));
      }
      floor = ceiling;
    });
    labels.forEach((label) => area.appendChild(label));
    data.labels.forEach((label) => addSlottedCategory(categories, label));
    area.appendChild(element("div", "kit-baseline kit-faint", { top: "100%" }));
    chart.primaryRange = range;
  }

  function largestMagnitude(values) {
    return Math.max(0, ...values.map(Math.abs));
  }

  function lineNeedsOwnAxis(columnValues, lineValues, unitsDiffer) {
    if (unitsDiffer) return true;
    const columns = largestMagnitude(columnValues);
    const line = largestMagnitude(lineValues);
    if (!columns || !line) return false;
    return Math.max(columns, line) / Math.min(columns, line) > separateAxisRatio;
  }

  function stepsBeyond(extent, step) {
    return extent > 0 ? Math.floor(extent / step) + 1 : 0;
  }

  function zeroAlignedRanges(groups) {
    const steps = groups.map((values) => roundStep((Math.max(0, ...values) - Math.min(0, ...values)) / tickIntervals || 1));
    const below = Math.max(...groups.map((values, index) => stepsBeyond(-withRoomBelow(Math.min(0, ...values), Math.max(0, ...values)), steps[index])));
    const above = Math.max(...groups.map((values, index) => stepsBeyond(Math.max(0, ...values), steps[index]))) || (below ? 0 : 1);
    return steps.map((step) => ({ ...scaledRange(-below * step, above * step), step }));
  }

  function comboRanges(columnValues, lineValues, ownAxis) {
    if (ownAxis) return zeroAlignedRanges([columnValues, lineValues]);
    const shared = zeroAlignedRanges([[...columnValues, ...lineValues]])[0];
    return [shared, shared];
  }

  function addRightTicks(chart, area, range, parts) {
    chart.classList.add("kit-right-axis");
    const row = element("div", "kit-axis-row");
    const rail = element("div", "kit-tick-rail");
    area.replaceWith(row);
    row.append(area, rail);
    axisTicks(range, parts).forEach(({ share, text }) => {
      const tick = element("span", `kit-tick kit-right ${edgeTickClasses[100 - share] || ""}`.trim(), { top: percent(100 - share) });
      tick.textContent = text;
      rail.appendChild(tick);
    });
  }

  function renderCombo(figure, data, chart, formats) {
    const columns = { labels: data.labels, series: data.series.slice(0, -1) };
    const line = data.series[data.series.length - 1];
    const lineIndex = data.series.length - 1;
    const color = chartColors(figure, data.series)[lineIndex];
    const columnValues = columns.series.flatMap((item) => item.values);
    const ownAxis = lineNeedsOwnAxis(columnValues, line.values, withUnit("", formats[0]) !== withUnit("", formats[lineIndex]));
    const [columnScale, lineScale] = comboRanges(columnValues, line.values, ownAxis);
    const { area, xOf } = renderColumns(figure, columns, chart, formats, "combo", columnScale);
    const position = (index, value) => ({ x: xOf(index), y: (1 - lineScale.share(value)) * 100 });
    const points = line.values.map((value, index) => [position(index, value).x * 10, position(index, value).y * 10]);
    area.appendChild(polylineLayer(color, points, false));
    addDots(area, line.values, color, position);
    const inkOver = columnInkOver(figure, columns, columnScale, chartColors(figure, data.series));
    lineLabels(line.values, lineIndex, formats[lineIndex].format, position, data.labels.length <= 8, (index, value) => value < 0, inkOver).forEach((label) => area.appendChild(label));
    if (ownAxis) addRightTicks(chart, area, lineScale, formats[lineIndex]);
    chart.primaryRange = columnScale;
    chart.secondaryRange = ownAxis ? lineScale : null;
  }

  function roundStep(span) {
    const magnitude = 10 ** Math.floor(Math.log10(span));
    const multiple = roundStepMultiples.find((candidate) => span / magnitude <= candidate);
    return multiple * magnitude;
  }

  function tickedRange(values) {
    const padded = niceRange(values, false);
    const step = roundStep((padded.maximum - padded.minimum) / tickIntervals);
    const range = scaledRange(Math.floor(padded.minimum / step) * step, Math.ceil(padded.maximum / step) * step);
    return { ...range, step };
  }

  function stepDecimals(step) {
    return Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
  }

  function axisTicks(range, parts) {
    const decimals = stepDecimals(range.step);
    const formatter = new Intl.NumberFormat(locale(), { maximumFractionDigits: decimals, minimumFractionDigits: decimals });
    const count = Math.round((range.maximum - range.minimum) / range.step);
    return Array.from({ length: count + 1 }, (_, index) => {
      const value = range.minimum + index * range.step;
      return { share: Math.round(range.share(value) * 1000) / 10, text: withUnit(formatter.format(value), parts) };
    });
  }

  function scatterColor(figure, label) {
    const highlight = highlighted(figure);
    return !highlight || label === highlight ? "var(--accent)" : restInk;
  }

  function renderScatter(figure, data, chart, formats) {
    chart.classList.add("kit-scatter");
    const [horizontal, vertical] = data.series;
    const xRange = tickedRange(horizontal.values);
    const yRange = tickedRange(vertical.values);
    const verticalTitle = element("span", "kit-axis-title");
    verticalTitle.textContent = vertical.name;
    const { area, categories } = categoryAxis(chart, "kit-scatter-area");
    chart.insertBefore(verticalTitle, area);
    const horizontalTitle = element("span", "kit-axis-title kit-axis-x");
    horizontalTitle.textContent = horizontal.name;
    chart.appendChild(horizontalTitle);
    axisTicks(yRange, formats[1]).forEach(({ share, text }) => {
      area.appendChild(element("div", "kit-gridline", { top: percent(100 - share) }));
      const tick = element("span", `kit-tick ${edgeTickClasses[100 - share] || ""}`.trim(), { top: percent(100 - share) });
      tick.textContent = text;
      area.appendChild(tick);
    });
    axisTicks(xRange, formats[0]).forEach(({ share, text }) => {
      area.appendChild(element("div", "kit-gridline kit-vertical", { left: percent(share) }));
      addCategory(categories, text, share).classList.add(edgeTickClasses[share] || "kit-middle");
    });
    const position = (index) => ({ x: xRange.share(horizontal.values[index]) * 100, y: (1 - yRange.share(vertical.values[index])) * 100 });
    data.labels.forEach((label, index) => {
      const point = position(index);
      const color = scatterColor(figure, label);
      area.appendChild(element("i", "kit-dot kit-last", { left: percent(point.x), top: percent(point.y), "border-color": color, background: color }));
    });
    data.labels.forEach((label, index) => {
      const point = position(index);
      const onLeft = point.x > scatterLabelSwitchShare;
      const muted = scatterColor(figure, label) === restInk ? " kit-muted" : "";
      area.appendChild(valueLabel(label, `${onLeft ? "kit-start" : "kit-end"} kit-point-name${muted}`, { left: percent(point.x), top: percent(point.y) }, { series: 0, index, position: onLeft ? "l" : "r" }));
    });
    chart.primaryRange = xRange;
    chart.secondaryRange = yRange;
  }

  function donutCenter(figure, data) {
    const values = data.series[0].values;
    const total = values.reduce((sum, value) => sum + value, 0);
    return figure.getAttribute("data-center") || `${Math.round((values[0] / total) * 100)}%`;
  }

  function donutCenterLabel(figure, data) {
    return figure.getAttribute("data-center-label") || data.labels[0];
  }

  function renderDonut(figure, data, chart, formats, isPie) {
    chart.classList.add("kit-donut");
    const values = data.series[0].values;
    const total = values.reduce((sum, value) => sum + value, 0);
    const colors = seriesColors(values.length);
    const ring = element("div", "kit-donut-ring");
    const radius = isPie ? 50 : 80;
    const strokeWidth = isPie ? 100 : 40;
    const circumference = 2 * Math.PI * radius;
    let offset = 0;
    values.forEach((value, index) => {
      const length = (value / total) * circumference;
      const gap = values.length > 1 ? 1.5 : 0;
      const slice = svgElement("circle", { cx: 100, cy: 100, r: radius, fill: "none", stroke: "currentColor", "stroke-width": strokeWidth, "stroke-dasharray": `${Math.max(0, length - gap)} ${circumference}`, "stroke-dashoffset": -offset, transform: "rotate(-90 100 100)" });
      ring.appendChild(svgLayer(colors[index], "0 0 200 200", "xMidYMid meet", [slice]));
      offset += length;
    });
    const said = donutCenter(figure, data).trim();
    const isSaidLarge = Array.from(figure.closest("section").querySelectorAll(".figure")).some((large) => large.textContent.trim() === said);
    if (!isPie && !isSaidLarge) {
      const center = element("div", "kit-donut-center");
      const big = element("b");
      big.textContent = donutCenter(figure, data);
      const caption = element("span");
      caption.textContent = donutCenterLabel(figure, data);
      center.append(big, caption);
      ring.appendChild(center);
    }
    const legend = element("div", "kit-donut-legend");
    const valuesAreShares = withUnit("", formats[0]).trim() === "%";
    data.labels.forEach((label, index) => {
      const row = element("div");
      const name = element("span");
      name.textContent = label;
      const amount = element("b");
      amount.textContent = formats[0].format(values[index]);
      row.append(element("i", "kit-swatch"), name, amount);
      if (!valuesAreShares) {
        const share = element("span", "kit-share");
        share.textContent = `${Math.round((values[index] / total) * 100)}%`;
        row.appendChild(share);
      }
      row.firstChild.style.setProperty("background", colors[index]);
      legend.appendChild(row);
    });
    chart.append(ring, legend);
  }

  const chartRenderers = {
    column: (figure, data, chart, formats) => renderColumns(figure, data, chart, formats, "clustered"),
    stacked: (figure, data, chart, formats) => renderColumns(figure, data, chart, formats, "stacked"),
    stacked100: (figure, data, chart, formats) => renderColumns(figure, data, chart, formats, "percent"),
    bar: (figure, data, chart, formats) => renderBars(figure, data, chart, formats),
    line: (figure, data, chart, formats) => renderLine(figure, data, chart, formats),
    area: (figure, data, chart, formats) => renderArea(figure, data, chart, formats),
    combo: (figure, data, chart, formats) => renderCombo(figure, data, chart, formats),
    scatter: (figure, data, chart, formats) => renderScatter(figure, data, chart, formats),
    donut: (figure, data, chart, formats) => renderDonut(figure, data, chart, formats, false),
    pie: (figure, data, chart, formats) => renderDonut(figure, data, chart, formats, true),
  };

  function legendSeries(type, data) {
    if (type === "scatter") return [];
    return data.series.length > 1 ? data.series : [];
  }

  function renderChart(figure) {
    Array.from(figure.children).filter((child) => child.classList.contains("kit-chart")).forEach((previous) => previous.remove());
    const type = figure.getAttribute("data-chart");
    const renderer = chartRenderers[type];
    if (!renderer) return;
    const data = chartData(figure);
    const chart = element("div", `kit-chart kit-chart-${type}`);
    figure.insertBefore(chart, figure.firstChild);
    const legend = legendSeries(type, data);
    if (legend.length) chart.appendChild(legendFor(legend, chartColors(figure, legend)));
    const formats = seriesFormats(figure, type, data.series);
    renderer(figure, data, chart, formats);
    chart.setAttribute("data-native-chart", "");
    chart.nativeChart = nativeChart(figure, type, data, formats, chart);
  }

  function rangeLimits(range) {
    if (!range) return null;
    return range.step ? { minimum: range.minimum, maximum: range.maximum, step: range.step } : { minimum: range.minimum, maximum: range.maximum };
  }

  function nativeBars(type, data) {
    const stacks = type === "stacked" || type === "stacked100";
    return barsPerGroup(type === "combo" ? data.series.length - 1 : data.series.length, stacks);
  }

  function gapWidth(type, data) {
    const bars = nativeBars(type, data);
    const share = bandFill(bars);
    return Math.round(((1 - share) / share) * (bars / barShareOfSlot(bars)) * 100);
  }

  function barOverlap(type, data) {
    const drawnShare = barShareOfSlot(nativeBars(type, data));
    return drawnShare < 1 ? -Math.round(((1 - drawnShare) / drawnShare) * 100) : 0;
  }

  function pointColors(figure, type, data) {
    if (type === "donut" || type === "pie") return [seriesColors(data.labels.length)];
    if (type === "scatter") return [data.labels.map((label) => scatterColor(figure, label))];
    const colors = chartColors(figure, data.series);
    const usesHighlight = type === "column" || type === "bar";
    return data.series.map((_, seriesIndex) => data.labels.map((label) => (usesHighlight ? barColor(figure, data, seriesIndex, label, colors) : colors[seriesIndex])));
  }

  function nativeChart(figure, type, data, formats, chart) {
    return {
      type,
      labels: data.labels,
      series: data.series,
      units: formats.map((format) => format.unit),
      unitPrefixes: formats.map((format) => format.prefix),
      decimals: formats.map((format) => format.decimals),
      startsAtZero: type !== "line" || lineStartsAtZero(figure),
      valueRange: rangeLimits(chart.primaryRange),
      secondaryRange: rangeLimits(chart.secondaryRange),
      gapWidth: gapWidth(type, data),
      overlap: barOverlap(type, data),
      colors: { series: chartColors(figure, data.series), points: pointColors(figure, type, data), grid: "var(--line)", axis: faintAxisTypes.has(type) ? "var(--faint)" : "var(--ink)", background: "var(--paper)" },
      text: { category: ".kit-category", legend: ".kit-legend > span, .kit-donut-legend span", share: ".kit-donut-legend b", axisTitle: ".kit-axis-title", tick: ".kit-tick" },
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

  const headingSelector = "[data-title], h1, h2, h3, h4, .title, .heading, .display, .lead, [data-asks] > li";
  const tightGap = 8;
  const neighbourGap = 24;
  const groupGap = 20;
  const figureGap = 40;
  const widestRowPadding = 40;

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
    const headings = Array.from(slide.querySelectorAll(headingSelector)).filter((heading) => !heading.closest("aside, table, .kit-foot, .kit-across > * > *:first-child"));
    headings.forEach((heading) => heading.style.removeProperty("max-width"));
    if (!headings.length) return;
    if (layOut) await layOut(slide);
    const wrapped = headings.map((heading) => ({ heading, words: wordBoxes(heading) })).filter(({ words }) => new Set(words.map((word) => Math.round(word.top / tightGap))).size > 1);
    wrapped.forEach(({ heading, words }) => heading.style.setProperty("max-width", `${balancedWidth(words, fontSize(heading) * 0.28, boxSize(heading).width) + tightGap}px`));
    if (wrapped.length && layOut) await layOut(slide);
  }

  const openingSelector = "h2, h3, h4, .heading, .rule, .label, .kit-step";

  function opensGroup(part) {
    return part.matches(openingSelector) || Boolean(part.matches("div") && part.firstElementChild?.matches("h2, h3, h4, .heading, .label"));
  }

  const figureSelector = ".figure, .figure-medium";

  function opensWithFigure(part) {
    return part.matches(figureSelector) || Boolean(part.matches("div") && part.firstElementChild?.matches(figureSelector));
  }

  function stackSpace(upper, lower) {
    if (opensWithFigure(lower)) return upper.matches(".label, h2, h3, h4, .heading") ? "var(--s1)" : "var(--s4)";
    if (opensGroup(lower)) return "var(--s3)";
    if (upper.matches("h1, h2, h3, h4, .title, .heading, .label, .figure-medium") || lower.matches("li")) return "var(--s1)";
    return "var(--s2)";
  }

  function standsTight(upper, lower) {
    const [above, below] = [upper.getBoundingClientRect(), lower.getBoundingClientRect()];
    if (!above.width || !below.width || getComputedStyle(lower).position === "absolute" || getComputedStyle(upper).position === "absolute") return false;
    return above.left < below.right && below.left < above.right && Math.abs(below.top - above.bottom) <= (opensGroup(lower) && !upper.matches(openingSelector) ? groupGap : tightGap);
  }

  function releasePlacedParts(slide) {
    Array.from(slide.children).filter((part) => getComputedStyle(part).position === "absolute").forEach((part) => part.style.setProperty("margin-top", "0"));
  }

  function lookSpace(slide, name) {
    const probe = element("i", "", { position: "absolute", "margin-top": `var(--${name})` });
    slide.appendChild(probe);
    const space = parseFloat(getComputedStyle(probe).marginTop) || 0;
    probe.remove();
    return space;
  }

  async function openUnderTitle(slide, layOut) {
    const title = slide.querySelector("[data-title]");
    const lower = title?.nextElementSibling;
    if (!lower || !filledTypes.has(slide.getAttribute("data-type"))) return;
    if (layOut) await layOut(slide);
    const [above, below] = [title.getBoundingClientRect(), lower.getBoundingClientRect()];
    const missing = lookSpace(slide, lower.matches("p:not(:has(.figure))") ? "s3" : "s4") - (below.top - above.bottom);
    if (!above.width || !below.width || missing <= 1) return;
    lower.style.setProperty("margin-top", `${(parseFloat(getComputedStyle(lower).marginTop) || 0) + missing}px`);
    if (layOut) await layOut(slide);
  }

  async function hangClosing(slide, layOut) {
    const first = slide.querySelector(":scope > [data-title]")?.nextElementSibling;
    if (!layOut || !first || slide.getAttribute("data-type") !== "closing" || slide.matches(".kit-last-word") || first.matches(".kit-ask-list")) return;
    await layOut(slide);
    if (contentReach(slide) > hungReach) return;
    const drawn = Array.from(slide.querySelectorAll(":scope > :not([data-title], aside, style, .kit-logo) *, :scope > :not([data-title], aside, style, .kit-logo)"));
    const lowest = Math.max(...drawn.filter(holdsInk).map((part) => part.getBoundingClientRect().bottom + groundPadding(part)));
    const room = innerBottom(slide) - lowest;
    if (!(room > 0)) return;
    first.style.setProperty("margin-top", `${(parseFloat(getComputedStyle(first).marginTop) || 0) + room}px`);
    first.setAttribute("data-kit-hung", "");
    await layOut(slide);
  }

  function firstRowSlack(table) {
    const cells = Array.from(table.querySelector("tr")?.children || []);
    const slacks = cells.map((cell) => {
      const style = getComputedStyle(cell);
      const texts = wordBoxes(cell);
      return texts.length ? boxSize(cell).height - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom) - linesHeight(cell, texts) : Infinity;
    });
    return slacks.length ? Math.min(...slacks) : 0;
  }

  function linesHeight(cell, words) {
    return new Set(words.map((word) => Math.round(word.top / tightGap))).size * parseFloat(getComputedStyle(cell).lineHeight);
  }

  async function fillColumns(slide, layOut) {
    const cells = Array.from(slide.querySelectorAll("th, td"));
    if (!cells.length) return;
    if (layOut) await layOut(slide);
    const narrow = cells.map((cell) => ({ cell, box: cell.getBoundingClientRect(), next: cell.nextElementSibling?.getBoundingClientRect() })).filter(({ box, next }) => next && next.left - box.right > tightGap);
    narrow.forEach(({ cell, box, next }) => {
      cell.style.setProperty("box-sizing", "border-box");
      cell.style.setProperty("width", `${next.left - box.left}px`);
    });
  }

  async function releaseStretchedTables(slide, layOut) {
    if (layOut) await layOut(slide);
    const stretched = Array.from(slide.querySelectorAll("table")).filter((table) => {
      const slack = firstRowSlack(table);
      return Number.isFinite(slack) && slack > tightGap;
    });
    stretched.forEach((table) => {
      table.style.setProperty("flex", "none");
      table.style.setProperty("height", "auto");
    });
    if (stretched.length && layOut) await layOut(slide);
  }

  function innerBottom(holder) {
    const style = getComputedStyle(holder);
    return holder.getBoundingClientRect().bottom - (parseFloat(style.paddingBottom) || 0) - (parseFloat(style.borderBottomWidth) || 0);
  }

  function lowestBelow(part) {
    const bottom = part.getBoundingClientRect().bottom;
    const below = Array.from(part.parentElement.children).filter((other) => other !== part && !other.matches("aside, style, .kit-foot, .kit-logo") && getComputedStyle(other).position !== "absolute");
    return Math.max(0, ...below.map((other) => other.getBoundingClientRect()).filter((box) => box.right > box.left && box.top >= bottom - 1).map((box) => box.bottom));
  }

  function roomBelow(part, slide) {
    let lowest = part.getBoundingClientRect().bottom;
    for (let holder = part; holder !== slide; holder = holder.parentElement) lowest = Math.max(lowest, lowestBelow(holder));
    return innerBottom(slide) - lowest;
  }

  function sharedRoom(list, lists, slide) {
    const box = list.getBoundingClientRect();
    const stacked = lists.map((other) => other.getBoundingClientRect()).filter((other) => other.left < box.right && other.right > box.left);
    return roomBelow(list, slide) / stacked.length;
  }

  const verticalPadding = [["padding-top", "paddingTop"], ["padding-bottom", "paddingBottom"]];

  function growPadding(cells, added) {
    cells.forEach((cell) => verticalPadding.forEach(([name, property]) => cell.style.setProperty(name, `${parseFloat(getComputedStyle(cell)[property]) + added}px`)));
  }

  function listRows(list) {
    if (!list.matches("table")) return Array.from(list.children).map((row) => [row]);
    return Array.from(list.querySelectorAll("tr")).filter((row) => row.querySelector("td")).map((row) => Array.from(row.children));
  }

  async function spreadRows(slide, layOut) {
    if (!filledTypes.has(slide.getAttribute("data-type"))) return;
    const lists = Array.from(slide.querySelectorAll(".rows, .kit-ask-list, table"));
    if (!lists.length) return;
    if (layOut) await layOut(slide);
    const loose = lists.map((list) => ({ rows: listRows(list), room: sharedRoom(list, lists, slide) + listSlack(list) })).filter(({ rows, room }) => rows.length && room > tightGap);
    loose.forEach(({ rows, room }) => growPadding(rows.flat(), Math.min(widestRowPadding, room / (2 * rows.length))));
    if (loose.length && layOut) await layOut(slide);
  }

  function listSlack(list) {
    return Math.max(0, list.getBoundingClientRect().bottom - Math.max(0, ...Array.from(list.matches("table") ? list.querySelectorAll("tr") : list.children).map((row) => row.getBoundingClientRect().bottom)));
  }

  const figureWords = "p, .label, .small, small, .heading, h2, h3, h4";

  async function joinFigureWords(slide, layOut) {
    slide.querySelectorAll("[data-kit-joined]").forEach((words) => {
      words.style.removeProperty("margin-top");
      words.removeAttribute("data-kit-joined");
    });
    if (layOut) await layOut(slide);
    const nearest = lookSpace(slide, "s2");
    const apart = Array.from(slide.querySelectorAll(".figure, .figure-medium")).map((figure) => ({ figure, words: figure.nextElementSibling })).filter(({ words }) => words?.matches(figureWords) && !words.matches(".rule, .hair")).map(({ figure, words }) => ({ words, spare: words.getBoundingClientRect().top - figure.getBoundingClientRect().bottom - nearest - (parseFloat(getComputedStyle(figure).marginBottom) || 0) })).filter(({ spare }) => spare > tightGap);
    apart.forEach(({ words, spare }) => {
      words.style.setProperty("margin-top", `${(parseFloat(getComputedStyle(words).marginTop) || 0) - spare}px`);
      words.setAttribute("data-kit-joined", "");
    });
    if (apart.length && layOut) await layOut(slide);
  }

  async function separateStacks(slide, layOut) {
    releasePlacedParts(slide);
    if (layOut) await layOut(slide);
    const parts = Array.from(slide.querySelectorAll("*")).filter((part) => !part.closest("aside, table, figure, svg, .rows > *, .kit-foot") || part.matches("table, figure"));
    const tight = parts.filter((part) => part.previousElementSibling && !part.parentElement.closest("p, span, h1, h2, h3, h4, table, figure, svg, .rows") && standsTight(part.previousElementSibling, part));
    tight.forEach((part) => part.style.setProperty("margin-top", stackSpace(part.previousElementSibling, part)));
    if (tight.length && layOut) await layOut(slide);
  }

  const smallerSpaces = { s6: "s5", s5: "s4", s4: "s3", s3: "s2" };

  async function tightenFullPage(slide, layOut) {
    const names = Object.keys(smallerSpaces);
    names.forEach((name) => slide.style.removeProperty(`--${name}`));
    if (layOut) await layOut(slide);
    if (contentReach(slide) <= 1.01) return;
    const spaces = Object.fromEntries(names.map((name) => [name, `${lookSpace(slide, smallerSpaces[name])}px`]));
    names.forEach((name) => slide.style.setProperty(`--${name}`, spaces[name]));
    if (layOut) await layOut(slide);
  }

  const groundSelector = ".panel, .tint, .sides > *, div.inverse";
  const sparseReach = 0.85;
  const emptyReach = 0.66;
  const largerCopy = { table: "body", body: "lead", lead: "heading" };

  function holdsInk(part) {
    return !part.children.length || Array.from(part.childNodes).some((node) => node.nodeType === textNodeType && node.textContent.trim());
  }

  function groundPadding(part) {
    const ground = part.closest(groundSelector);
    return ground && ground !== part ? parseFloat(getComputedStyle(ground).paddingBottom) || 0 : 0;
  }

  function contentReach(slide) {
    const frame = slide.getBoundingClientRect();
    const style = getComputedStyle(slide);
    const [top, bottom] = [frame.top + parseFloat(style.paddingTop), frame.bottom - parseFloat(style.paddingBottom)];
    const parts = Array.from(slide.querySelectorAll("*")).filter((part) => !part.closest("aside, style, .kit-foot, .kit-logo"));
    const lowest = Math.max(top, ...parts.filter((part) => holdsInk(part) || part.matches("figure, svg, .panel, .tint, .inverse, .fill")).filter((part) => !part.matches(".sides > *")).map((part) => part.getBoundingClientRect().bottom));
    return (lowest - top) / (bottom - top);
  }

  const largestCopy = { body: "heading", lead: "title" };
  const hungReach = 0.8;
  const stepGrowth = 1.7;
  const looseRowShare = 0.8;
  const sparseColumn = 0.7;
  const besidePictureCopy = { body: "lead", lead: "heading" };

  function setCopySizes(slide, larger) {
    const sizes = Object.entries(larger).map(([name, taken]) => [name, lookSize(slide, taken)]);
    sizes.forEach(([name, size]) => slide.style.setProperty(`--size-${name}`, `${size}px`));
  }

  function clearCopySizes(slide) {
    Object.keys(largerCopy).forEach((name) => slide.style.removeProperty(`--size-${name}`));
  }

  async function enlargeSparseCopy(slide, layOut) {
    clearCopySizes(slide);
    if (!filledTypes.has(slide.getAttribute("data-type"))) return;
    if (layOut) await layOut(slide);
    const isLarger = contentReach(slide) <= sparseReach && await tryCopySizes(slide, largerCopy, {}, 1, layOut);
    if (slide.querySelector(".sides") && contentReach(slide) <= emptyReach) await tryCopySizes(slide, { ...largerCopy, ...largestCopy }, largerCopy, 0.92, layOut);
    if (!isLarger) await enlargeCopyBesidePicture(slide, layOut);
    if (!hasLooseTable(slide)) return;
    const [copy, lines] = [isLarger ? largerCopy : {}, tableLines(slide)];
    await tryCopySizes(slide, { ...copy, table: "lead" }, copy, 1, layOut, () => tableLines(slide) === lines);
  }

  const pictureSelector = "[data-drawing], figure[data-chart], img";

  function columnsBesidePicture(picture, slide) {
    for (let part = picture; part !== slide; part = part.parentElement) {
      const own = part.getBoundingClientRect();
      const beside = Array.from(part.parentElement.children).filter((other) => {
        const box = other.getBoundingClientRect();
        return other !== part && box.right > box.left && (box.left >= own.right - 1 || box.right <= own.left + 1) && box.top < own.bottom && box.bottom > own.top;
      });
      if (beside.length) return beside.filter((column) => column.querySelector("p, li") && !column.querySelector(pictureSelector) && !column.matches(".kit-foot"));
    }
    return [];
  }

  function inkBottom(part) {
    return Math.max(0, ...[part, ...part.querySelectorAll("*")].filter(holdsInk).map((held) => held.getBoundingClientRect().bottom));
  }

  async function enlargeCopyBesidePicture(slide, layOut) {
    if (!layOut) return;
    const columns = new Set(Array.from(slide.querySelectorAll(pictureSelector)).filter((picture) => !picture.closest("aside, .kit-logo")).flatMap((picture) => columnsBesidePicture(picture, slide)));
    for (const column of columns) {
      const top = column.getBoundingClientRect().top;
      const room = innerBottom(slide) - top;
      if (inkBottom(column) - top > room * sparseColumn) continue;
      setCopySizes(column, besidePictureCopy);
      column.style.setProperty("font-size", "var(--size-body)");
      column.setAttribute("data-kit-larger", "");
      await layOut(slide);
      if (inkBottom(column) - top <= room && contentReach(slide) <= 1.01) continue;
      clearLargerColumn(column);
      await layOut(slide);
    }
  }

  function clearLargerColumn(column) {
    clearCopySizes(column);
    column.style.removeProperty("font-size");
    column.removeAttribute("data-kit-larger");
  }

  function hasLooseTable(slide) {
    const tables = Array.from(slide.querySelectorAll("table"));
    return tables.length === 1 && tables.every((table) => {
      const rows = listRows(table);
      return rows.length && roomBelow(table, slide) + listSlack(table) > rows.reduce((height, [cell]) => height + boxSize(cell).height, 0) * looseRowShare;
    });
  }

  function tableLines(slide) {
    const cells = Array.from(slide.querySelectorAll("td"));
    return cells.reduce((count, cell) => count + new Set(wordBoxes(cell).map((word) => Math.round(word.top / tightGap))).size, 0);
  }

  async function tryCopySizes(slide, sizes, before, fullReach, layOut, reads = () => true) {
    clearCopySizes(slide);
    setCopySizes(slide, sizes);
    if (layOut) await layOut(slide);
    if (contentReach(slide) <= fullReach && reads()) return true;
    clearCopySizes(slide);
    setCopySizes(slide, before);
    if (layOut) await layOut(slide);
    return false;
  }

  function roomUnderText(list, slide) {
    const lowest = Math.max(...Array.from(list.querySelectorAll("*")).filter(holdsInk).map((part) => part.getBoundingClientRect().bottom));
    return roomBelow(list, slide) + list.getBoundingClientRect().bottom - lowest;
  }

  async function growSteps(slide, layOut) {
    const numbers = Array.from(slide.querySelectorAll(".kit-step"));
    if (!numbers.length || !filledTypes.has(slide.getAttribute("data-type"))) return;
    if (layOut) await layOut(slide);
    const room = Math.min(...numbers.map((number) => roomUnderText(number.closest(".steps"), slide)));
    const size = fontSize(numbers[0]);
    const grown = Math.floor(Math.min(size * stepGrowth, size + room));
    if (grown <= size) return;
    numbers.forEach((number) => {
      number.style.setProperty("font-size", `${grown}px`);
      number.setAttribute("data-kit-fitted", "");
    });
    if (layOut) await layOut(slide);
  }

  function lookSize(host, name) {
    const probe = element("i", "", { "font-size": `var(--size-${name})` });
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

  function labelRoom(chart) {
    const { type, labels, series } = chart.nativeChart;
    const bars = type === "bar" || type === "column" ? series.length : 1;
    const area = boxSize(chart.querySelector(".kit-plot-area, .kit-bar-area"));
    const slots = labels.length * bars;
    return type === "bar" ? { width: area.width * barLabelShare, height: area.height / slots } : { width: area.width / slots, height: Infinity };
  }

  function fittingLabelSize(chart, labels) {
    if (labels.some((label) => label.matches(".kit-inside, .kit-line-end, .kit-line-above"))) return "table";
    const room = labelRoom(chart);
    const drawn = fontSize(labels[0]);
    const widest = Math.max(...labels.map(drawnWidth));
    return labelSizes.find((name) => {
      const size = lookSize(chart, name);
      return (widest * size) / drawn <= room.width * 0.94 && size * 1.3 <= room.height;
    }) || "small";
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
    placed.forEach(({ label }, index) => {
      if (!meetsNext[index]) return;
      if (meetsNext[index - 1]) return label.remove();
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

  async function fitDataLabels(slide, layOut) {
    const charts = Array.from(slide.querySelectorAll("[data-native-chart]")).filter((chart) => chart.querySelector(".kit-data-label:not(.kit-point-name)"));
    if (!charts.length) return;
    charts.forEach((chart) => chart.setAttribute("data-label-size", labelSizes[0]));
    charts.forEach((chart) => chart.querySelector(".kit-bar-area")?.style.removeProperty("margin-right"));
    if (layOut) await layOut(slide);
    charts.forEach((chart) => chart.setAttribute("data-label-size", fittingLabelSize(chart, Array.from(chart.querySelectorAll(".kit-data-label:not(.kit-point-name)")))));
    if (layOut) await layOut(slide);
    charts.forEach(keepBarLabelsInside);
    if (layOut) await layOut(slide);
  }

  function roomEnd(slide, figure) {
    const margin = slide.getBoundingClientRect().right - parseFloat(getComputedStyle(slide).paddingRight);
    const own = figure.getBoundingClientRect();
    const beside = Array.from(slide.querySelectorAll("*"))
      .filter((part) => !part.contains(figure) && !figure.contains(part) && !part.closest("aside, style, .kit-foot"))
      .map((part) => part.getBoundingClientRect())
      .filter((box) => box.right > box.left && box.left > own.left + 1 && box.top < own.bottom && box.bottom > own.top);
    return Math.min(margin, groundEnd(figure), ...beside.map((box) => box.left - figureGap));
  }

  function groundEnd(part) {
    const ground = part.closest(groundSelector);
    return ground ? ground.getBoundingClientRect().right - parseFloat(getComputedStyle(ground).paddingRight) : Infinity;
  }

  const leastFigureStep = 1.15;

  async function fitFigures(slide, layOut) {
    const figures = Array.from(slide.querySelectorAll(".figure"));
    if (!figures.length) return;
    figures.forEach((figure) => figure.style.removeProperty("font-size"));
    if (layOut) await layOut(slide);
    if (!boxSize(slide).width) return;
    const medium = lookSize(slide, "figure-medium");
    const fitted = figures.map((figure) => ({ figure, size: fontSize(figure), room: roomEnd(slide, figure) - figure.getBoundingClientRect().left, width: drawnWidth(figure) })).filter(({ room, width }) => width > room + 1);
    const tooWide = fitted.map(({ figure, size, room, width }) => ({ figure, fitting: Math.floor((size * room) / width) }));
    tooWide.forEach(({ figure, fitting }) => {
      if (fitting <= medium * leastFigureStep) return figure.classList.replace("figure", "figure-medium");
      figure.style.setProperty("font-size", `${fitting}px`);
      figure.setAttribute("data-kit-fitted", "");
    });
    if (tooWide.length && layOut) await layOut(slide);
  }

  function runsLong(text) {
    const size = fontSize(text);
    return boxSize(text).height > size * 1.08 * (displayLines + 0.5) || drawnWidth(text) > boxSize(text).width + 1;
  }

  async function fitDisplays(slide, layOut) {
    let long = Array.from(slide.querySelectorAll(".display, [data-title]")).filter((text) => fontSize(text) > lookSize(slide, "title"));
    long.forEach((text) => text.style.removeProperty("font-size"));
    if (layOut && long.length) await layOut(slide);
    for (long = long.filter(runsLong); long.length; long = long.filter(runsLong)) {
      const smallest = lookSize(slide, "title");
      long = long.filter((text) => fontSize(text) > smallest);
      long.forEach((text) => {
        text.style.setProperty("font-size", `${Math.max(smallest, Math.round(fontSize(text) * displayStep))}px`);
        text.setAttribute("data-kit-fitted", "");
      });
      if (layOut) await layOut(slide);
      if (!long.length) return;
    }
  }

  function alignNumbers() {
    document.querySelectorAll("section table").forEach((table) => {
      const rows = Array.from(table.querySelectorAll("tr")).map((row) => Array.from(row.children));
      const body = rows.filter((cells) => cells.some((cell) => cell.tagName === "TD"));
      const width = Math.max(0, ...body.map((cells) => cells.length));
      if (body.some((cells) => cells.length !== width || cells.some((cell) => cell.hasAttribute("colspan") || cell.hasAttribute("rowspan")))) return;
      for (let column = 1; column < width; column += 1) {
        const texts = body.map((cells) => cells[column].textContent.trim()).filter(Boolean);
        if (texts.length && texts.every((text) => numberCell.test(text))) rows.forEach((cells) => cells[column]?.classList.add("number"));
      }
    });
  }

  function drawFeet() {
    document.querySelectorAll(".kit-foot").forEach((foot) => foot.remove());
    slides().filter((slide) => footedTypes.has(slide.getAttribute("data-type"))).forEach((slide) => {
      const foot = element("div", "kit-foot");
      const title = element("span", "kit-foot-title");
      title.textContent = document.querySelector("title")?.textContent || "";
      const number = element("span", "kit-page-number");
      number.textContent = slide.getAttribute("data-page");
      foot.append(title, number);
      slide.appendChild(foot);
    });
  }

  const clearSpace = 0.06;
  const hungSide = 0.02;
  const commaDepth = "0.12em";
  const hungFigures = ".figure, .figure-medium, .kit-step";
  const largeText = `${hungFigures}, [data-title], h1, h2, h3, h4, .display, .title, .heading, [data-asks] > li, .kit-donut-center > b, .kit-data-label`;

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

  async function fitTickGutters(slide, layOut) {
    const charts = Array.from(slide.querySelectorAll(".kit-scatter, .kit-right-axis"));
    charts.forEach((chart) => chart.style.removeProperty("--tick-gutter"));
    if (!charts.length) return;
    if (layOut) await layOut(slide);
    charts.forEach((chart) => {
      const widest = Math.max(0, ...Array.from(chart.querySelectorAll(".kit-tick")).map((tick) => boxSize(tick).width));
      chart.style.setProperty("--tick-gutter", `${Math.ceil(widest)}px`);
    });
    if (layOut) await layOut(slide);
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
      image.style.setProperty("aspect-ratio", String(logo.ratio));
      if (getComputedStyle(slide).position === "static") slide.style.setProperty("position", "relative");
      slide.appendChild(image);
      if (logoNeedsPlate(logo, image)) image.classList.add("kit-plated");
    });
  }

  function contentRects(slide, logoImage) {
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
    slide.querySelectorAll("img, svg, canvas, table, figure").forEach((element) => {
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

  async function placeLogos(layOut) {
    for (const slide of slides()) {
      if (!slide.querySelector("img.kit-logo")) continue;
      let chosen = logoCorners[0];
      for (const corner of logoCorners) {
        const image = placeLogo(slide, corner);
        if (layOut) await layOut(slide);
        chosen = corner;
        const box = image.getBoundingClientRect();
        if (!contentRects(slide, image).some((rect) => overlaps(box, rect))) break;
      }
      placeLogo(slide, chosen);
      if (layOut) await layOut(slide);
    }
  }

  const drawingSelector = "svg[data-drawing]";
  const shapeSelector = "path, line, polyline, polygon, rect, circle, ellipse";
  const drawnPaints = { accent: "--accent-large", support: "--support", muted: "--faint", tint: "--tint", surface: "--surface", paper: "--paper" };
  const lineWidths = { accent: 7, muted: 2 };
  const plainLineWidth = 4;

  function paintName(shape) {
    return Object.keys(drawnPaints).find((name) => shape.classList.contains(name));
  }

  function hexPaint(host, variable) {
    const channels = resolvedChannels(host, `var(${variable})`) || [0, 0, 0];
    return `#${channels.map((channel) => Math.round(channel).toString(16).padStart(2, "0")).join("")}`;
  }

  function paintShapes(drawing) {
    const host = drawing.parentElement;
    drawing.querySelectorAll(shapeSelector).forEach((shape) => {
      const color = hexPaint(host, drawnPaints[paintName(shape)] || "--ink");
      const isSolid = shape.classList.contains("solid");
      shape.removeAttribute("style");
      const painted = { fill: isSolid ? color : "none", stroke: isSolid ? "none" : color, "stroke-linecap": "round", "stroke-linejoin": "round" };
      Object.entries(painted).forEach(([name, value]) => shape.setAttribute(name, value));
    });
  }

  const placeSelector = "figure[data-drawing]";
  const nodeSizes = ["lead", "body", "table", "small"];
  const nodePadding = { across: 24, down: 16 };
  const nodeLineHeight = 1.25;
  const nodeLines = 3;
  const [narrowestLink, widestNode, tallestNode, tallestRow] = [64, 360, 150, 230];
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
    return nodeSizes.find((name) => fits(lookSize(slide, name))) || nodeSizes.at(-1);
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
    const isAcross = size.width / rows.length >= Math.min(200, size.height / widest);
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

  function elbow(points) {
    return points.slice(1).reduce((path, [along, over], index) => {
      const [fromAlong, fromOver] = points[index];
      const turn = (fromAlong + along) / 2;
      return fromOver === over ? [...path, [along, over]] : [...path, [turn, fromOver], [turn, over], [along, over]];
    }, [points[0]]);
  }

  function linkLines({ node, places, routes, returns, lowest }) {
    const forward = routes.map(({ from, to, passed }) => {
      const [source, target] = [places.get(from), places.get(to)];
      const through = passed.flatMap((slot) => [[places.get(slot).start, places.get(slot).over], [places.get(slot).end, places.get(slot).over]]);
      return elbow([[source.end, source.over], ...through, [target.start, target.over]]);
    });
    const back = returns.map(([from, to], index) => {
      const [source, target, drop, aside] = [places.get(from), places.get(to), lowest + returnDrop + returnStep * index, (returnDrop + returnStep * index) / 2];
      const leaving = source.isLowest ? [[(source.start + source.end) / 2, source.over + node.over / 2]] : [[source.end, source.over], [source.end + aside, source.over]];
      const reaching = target.isLowest ? [[(target.start + target.end) / 2, target.over + node.over / 2]] : [[target.start - aside, target.over], [target.start, target.over]];
      return [...leaving, [leaving.at(-1)[0], drop], [reaching[0][0], drop], ...reaching];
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

  function lineLayer(figure, size, shapes) {
    const layer = svgElement("svg", { viewBox: `0 0 ${size.width} ${size.height}`, "data-native-drawing": figure.getAttribute("aria-label") || "drawing" });
    Object.entries({ position: "absolute", left: "0px", top: "0px", width: `${size.width}px`, height: `${size.height}px` }).forEach(([name, value]) => layer.style.setProperty(name, value));
    shapes.forEach((shape) => layer.appendChild(shape));
    figure.appendChild(layer);
  }

  function lineShape(points, color, width = linkWidth) {
    return svgElement("polyline", { points: pointText(points), fill: "none", stroke: color, "stroke-width": width, "stroke-linejoin": "round", "stroke-linecap": "round" });
  }

  function placedPart(className, box, text) {
    const part = element("div", className, Object.fromEntries(Object.entries(box).map(([name, value]) => [name, `${Math.round(value * 10) / 10}px`])));
    part.textContent = text;
    return part;
  }

  function drawLinks(slide, figure, size) {
    const links = JSON.parse(figure.getAttribute("data-links"));
    const names = Array.from(new Set(links.flat()));
    const plan = linkPlan(names, links, size);
    const turned = ([along, over]) => (plan.isAcross ? [along, over] : [over, along]);
    const color = hexPaint(figure, "--ink");
    const shapes = linkLines(plan).map((points) => points.map(turned)).flatMap((points) => {
      const head = arrowHead(points.at(-2), points.at(-1));
      const shaft = [...points.slice(0, -1), [(head[1][0] + head[2][0]) / 2, (head[1][1] + head[2][1]) / 2]];
      return [lineShape(shaft, color), svgElement("polygon", { points: pointText(head), fill: color })];
    });
    lineLayer(figure, size, shapes);
    const [width, height] = turned([plan.node.along, plan.node.over]);
    const textSize = nodeText(slide, names, { width, height });
    names.forEach((name) => {
      const place = plan.places.get(name);
      const [left, top] = turned([place.start, place.over - plan.node.over / 2]);
      const node = placedPart(`kit-node${name === figure.getAttribute("data-accent") ? " fill" : ""}`, { left, top, width, height }, "");
      const written = element("span", "", { "font-size": `var(--size-${textSize})` });
      written.textContent = name;
      node.appendChild(written);
      figure.appendChild(node);
    });
  }

  const markGap = 24;
  const markLevels = [-1, 1, -2, 2];
  const markInset = 16;

  const markSizes = [["heading", "body"], ["lead", "table"], ["body", "small"]];

  function placedMarks(figure, size, [labelSize, valueSize]) {
    const marks = JSON.parse(figure.getAttribute("data-positions")).map(({ label, at, shown }) => ({ label, value: shown, place: parseNumber(at) })).sort((first, second) => first.place - second.place);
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
    const tried = markSizes.map((names) => ({ names, marks: placedMarks(figure, size, names.map((name) => lookSize(slide, name))) }));
    return tried.find(({ marks }) => marks.every(({ level }) => level === markLevels[0])) || tried.at(-1);
  }

  function drawPositions(slide, figure, size) {
    const accent = figure.getAttribute("data-accent");
    const { names, marks } = largestMarks(slide, figure, size);
    const [labelHeight, valueHeight] = [lookSize(slide, names[0]) * 1.3, lookSize(slide, names[1]) * 1.45];
    const middle = size.height / 2;
    const reach = (level) => 36 + (Math.abs(level) - 1) * (labelHeight + valueHeight + markGap);
    const leaders = marks.map(({ x, level }) => lineShape([[x, middle], [x, middle + Math.sign(level) * reach(level)]], hexPaint(figure, "--faint"), 2));
    const dots = marks.map(({ x, label }) => svgElement("circle", { cx: x, cy: middle, r: label === accent ? 15 : 10, fill: hexPaint(figure, label === accent ? "--accent-large" : "--ink") }));
    lineLayer(figure, size, [...leaders, lineShape([[markInset, middle], [size.width - markInset, middle]], hexPaint(figure, "--ink"), 4), ...dots]);
    marks.forEach(({ label, value, left, width, level }) => {
      const top = level < 0 ? middle - reach(level) - labelHeight - valueHeight : middle + reach(level);
      const written = [placedPart(`kit-mark${label === accent ? " accent-text" : ""}`, { left, top, width, height: labelHeight }, label), placedPart("kit-mark kit-mark-value", { left, top: top + labelHeight, width, height: valueHeight }, value)];
      written.forEach((part, index) => part.style.setProperty("font-size", `var(--size-${names[index]})`));
      figure.append(...written);
    });
  }

  async function settleDiagrams(slide, layOut) {
    const figures = Array.from(slide.querySelectorAll(placeSelector));
    if (!figures.length) return;
    figures.forEach((figure) => figure.replaceChildren());
    if (layOut) await layOut(slide);
    figures.map((figure) => ({ figure, size: boxSize(figure) })).filter(({ size }) => size.width && size.height).forEach(({ figure, size }) => (figure.hasAttribute("data-links") ? drawLinks : drawPositions)(slide, figure, size));
    if (layOut) await layOut(slide);
  }

  const asksSelector = "[data-asks]";
  const askSteps = [1, 0.86, 0.74, 0.64];
  const askLineHeight = 1.15;
  const askLines = 2.2;

  async function fitAsks(slide, layOut) {
    const asks = slide.querySelector(asksSelector);
    if (!asks) return;
    slide.style.removeProperty("--size-figure-medium");
    const [title, medium, display] = ["title", "figure-medium", "display"].map((name) => lookSize(slide, name));
    const sizes = [...askSteps.map((share) => Math.round(display * share)).filter((size) => size > medium), medium];
    asks.setAttribute("data-kit-fitted", "");
    if (asks.children.length > 1) {
      asks.classList.add("kit-ask-list");
      slide.style.setProperty("--size-figure-medium", `${lookSize(slide, "heading")}px`);
      return;
    }
    slide.style.setProperty("--size-figure-medium", `${title}px`);
    for (const size of sizes) {
      asks.style.setProperty("font-size", `${size}px`);
      if (layOut) await layOut(slide);
      if (contentReach(slide) <= 1 && Array.from(asks.children).every((ask) => boxSize(ask).height <= size * askLineHeight * askLines)) return;
    }
  }

  const lastWordParts = "p, span, small, strong, address, aside, style, .kit-foot, .kit-logo";

  const growingParts = "img, figure, svg[data-drawing], table";

  function settleLeadIns() {
    slides().filter((slide) => filledTypes.has(slide.getAttribute("data-type"))).forEach((slide) => {
      const parts = Array.from(slide.children).filter((part) => !part.matches("aside, style, .kit-foot, .kit-logo"));
      const first = parts[parts.findIndex((part) => part.matches("[data-title]")) + 1];
      if (first && !first.matches(growingParts) && !first.querySelector(growingParts) && parts.slice(parts.indexOf(first) + 1).some((part) => part.matches(growingParts) || part.querySelector(growingParts))) first.classList.add("kit-lead-in");
    });
  }

  function setLastWord() {
    slides().filter((slide) => slide.getAttribute("data-type") === "closing" && slide.querySelector(":scope > [data-title]")).forEach((slide) => {
      const parts = Array.from(slide.querySelectorAll("*")).filter((part) => !part.matches("[data-title], [data-title] *"));
      if (parts.every((part) => part.matches(lastWordParts))) slide.classList.add("kit-last-word");
    });
  }

  function drawDrawings() {
    document.querySelectorAll(drawingSelector).forEach((drawing) => {
      drawing.setAttribute("data-native-drawing", drawing.getAttribute("aria-label") || "drawing");
      paintShapes(drawing);
    });
  }

  function drawingFrame(drawing) {
    const [left, top, width, height] = (drawing.getAttribute("viewBox") || "").split(/[\s,]+/).map(Number);
    const box = drawing.getBoundingClientRect();
    const scale = Math.min((box.right - box.left) / width, (box.bottom - box.top) / height);
    const [marginLeft, marginTop] = [(box.right - box.left - width * scale) / 2, (box.bottom - box.top - height * scale) / 2];
    return { scale, x: (value) => box.left + marginLeft + (value - left) * scale, y: (value) => box.top + marginTop + (value - top) * scale };
  }

  function keepProportions(drawing) {
    const [, , width, height] = (drawing.getAttribute("viewBox") || "").split(/[\s,]+/).map(Number);
    const { scale } = drawingFrame(drawing);
    if (!(scale > 0)) return;
    const kept = { flex: "none", width: `${Math.floor(width * scale)}px`, height: `${Math.floor(height * scale)}px`, "margin-left": "auto", "margin-right": "auto" };
    Object.entries(kept).forEach(([name, value]) => drawing.style.setProperty(name, value));
  }

  function weighLines(drawing, scale) {
    drawing.querySelectorAll(shapeSelector).forEach((shape) => shape.setAttribute("stroke-width", String(Math.round(((lineWidths[paintName(shape)] || plainLineWidth) / scale) * 100) / 100)));
  }

  const labelShift = { middle: "-50%", end: "-100%" };

  function liftLabel(slide, text, frame) {
    const origin = slide.getBoundingClientRect();
    const label = element("span", "kit-drawing-label", {
      left: `${frame.x(Number(text.getAttribute("x")) || 0) - origin.left}px`,
      top: `${frame.y(Number(text.getAttribute("y")) || 0) - origin.top}px`,
      transform: `translate(${labelShift[text.getAttribute("text-anchor")] || "0"}, -80%)`,
      color: `var(${text.classList.contains("accent") ? "--accent-text" : text.classList.contains("muted") ? "--muted" : text.classList.contains("paper") ? "--paper" : "--ink"})`,
    });
    label.textContent = text.textContent.trim();
    slide.appendChild(label);
    text.remove();
  }

  async function settleDrawings(slide, layOut) {
    const drawings = Array.from(slide.querySelectorAll(drawingSelector));
    if (!drawings.length || !layOut) return;
    await layOut(slide);
    drawings.forEach(keepProportions);
    await layOut(slide);
    drawings.map((drawing) => ({ drawing, frame: drawingFrame(drawing) })).filter(({ frame }) => frame.scale > 0).forEach(({ drawing, frame }) => {
      weighLines(drawing, frame.scale);
      drawing.querySelectorAll("text").forEach((text) => liftLabel(slide, text, frame));
    });
    if (getComputedStyle(slide).position === "static") slide.style.setProperty("position", "relative");
    await layOut(slide);
  }

  const headSelector = "h2, h3, h4, .heading, .title, strong, b";
  const writtenPosition = /^\D{0,5}0?(\d+)\D{0,3}$/;
  const wideRow = 900;

  function numberSteps() {
    const opensWithFigure = (step) => Boolean(step.firstElementChild?.matches(".figure, .figure-medium") || step.firstElementChild?.querySelector(".figure, .figure-medium"));
    const opensWithPosition = (step, index) => Number((step.firstElementChild?.textContent.trim().match(writtenPosition) || [])[1]) === index + 1;
    const lists = Array.from(document.querySelectorAll("section ol.steps")).map((list) => Array.from(list.children)).filter((steps) => !steps.every(opensWithFigure));
    lists.filter((steps) => steps.every(opensWithPosition)).flat().forEach((step) => step.firstElementChild.classList.add("kit-step"));
    lists.forEach((steps) => steps.forEach((step, index) => {
      if (!step.firstElementChild || step.firstElementChild.matches(".kit-step")) return;
      const number = element("b", "kit-step", { display: "block" });
      number.textContent = String(index + 1);
      step.insertBefore(number, step.firstChild);
    }));
  }

  async function setRowsAcross(slide, layOut) {
    const lists = Array.from(slide.querySelectorAll(".rows")).filter((list) => list.children.length && Array.from(list.children).every((row) => row.children.length > 1 && row.firstElementChild.matches(headSelector)));
    lists.forEach((list) => list.classList.remove("kit-across"));
    if (!lists.length) return;
    if (layOut) await layOut(slide);
    const wide = lists.filter((list) => boxSize(list).width >= wideRow);
    wide.forEach((list) => list.classList.add("kit-across"));
    if (wide.length && layOut) await layOut(slide);
  }

  function trimAfterFigures() {
    document.querySelectorAll("section span.figure, section span.figure-medium").forEach((figure) => {
      const following = figure.nextSibling;
      if (following?.nodeType === textNodeType) following.textContent = following.textContent.trimStart();
    });
  }

  function keepOwnShape() {
    document.querySelectorAll(`table, ${asksSelector}`).forEach((part) => part.classList.remove("rows", "steps", "sides"));
  }

  function prepare() {
    if (document.body.getAttribute("data-kit-prepared")) return;
    document.body.setAttribute("data-kit-prepared", "true");
    keepOwnShape();
    drawLogos();
    drawDrawings();
    numberSteps();
    setLastWord();
    settleLeadIns();
    drawFeet();
    alignNumbers();
    trimAfterFigures();
    document.querySelectorAll("section figure[data-chart]").forEach(renderChart);
    spaceDigits();
    separateUnits();
  }

  function resetFits(slide) {
    clearCopySizes(slide);
    slide.querySelectorAll("[data-kit-larger]").forEach(clearLargerColumn);
    slide.querySelectorAll("[data-kit-hung]").forEach((part) => part.style.removeProperty("margin-top"));
    slide.querySelectorAll(".kit-step").forEach((number) => number.style.removeProperty("font-size"));
    Array.from(slide.querySelectorAll(".rows, .kit-ask-list, table")).flatMap(listRows).flat().forEach((cell) => verticalPadding.forEach(([name]) => cell.style.removeProperty(name)));
  }

  async function render(layOut) {
    prepare();
    for (const slide of slides()) {
      resetFits(slide);
      await fitDisplays(slide, layOut);
      await fitAsks(slide, layOut);
      await setRowsAcross(slide, layOut);
      await balanceHeadings(slide, layOut);
      await fitFigures(slide, layOut);
      await joinFigureWords(slide, layOut);
      await separateStacks(slide, layOut);
      await openUnderTitle(slide, layOut);
      await fillColumns(slide, layOut);
      await releaseStretchedTables(slide, layOut);
      await tightenFullPage(slide, layOut);
      await enlargeSparseCopy(slide, layOut);
      await spreadRows(slide, layOut);
      await growSteps(slide, layOut);
      await hangClosing(slide, layOut);
      await fitDataLabels(slide, layOut);
      await fitLineEnds(slide, layOut);
      await fitTickGutters(slide, layOut);
      await squareRings(slide, layOut);
      await fitDonutCenters(slide, layOut);
      await settleDrawings(slide, layOut);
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

  window.deckKit = { render, ready: null, chartTypes: Object.keys(chartRenderers) };
  window.renderHook = render;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
