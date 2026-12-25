# Outline, page and anti-pattern guidance adapted from GenOffice packages/pipelines/src/slides/guides/design.md (Apache-2.0, Copyright 2026 Mainfunc, Inc.); see NOTICE.
from __future__ import annotations

from deck.composition import MAXIMUM_PAGES_PER_COMPOSITION
from deck.deck_preparation import DeckPreparation, ensure_prepared, prepare_deck
from deck.outline import MARK_MAXIMUM, PAGE_TYPES
from look.variables import SLIDE_SPACES


DESIGN_TOPIC = "design"

OUTLINE_LINES = (
    "The outline, outline.json: the content of every page before any page exists",
    '  {"core_hook": "one sentence with tension, a number or a counter-intuitive contrast", "pages": [{"title": "...", "type": "cover", "brief": ["what goes on the page, one fact per line, with the real figures"], "figures": [{"label": "what it measures", "value": "64", "unit": "곳"}], "photos": ["<listed path>"], "arrangement": "the shape of the content, then how it stands", "mark": "3단계"}]}',
    f"  type is {', '.join(PAGE_TYPES)}; the first page is the cover and the last the closing page. Every figure and name comes from the request or its attachments, or is calculated from their figures; leave out what they do not state.",
    '  figures holds every number the page shows large or charts, each with its unit ("" only for a bare count). Money takes its sign ("£", "$ per truck"; 원 and 만 원 stay words), a share "%", an angle "°". A figure of a chart with several series adds "series": "<series name>", and one the request states loosely keeps the word before it as "qualifier": "about" (under, up to, 약) and a word after it in the unit ("건 이상").',
    "  title is a sentence that says what the page proves, short enough for two lines (about 40 Korean or 60 Latin characters); the cover's names the subject in a few words. A figure's label is two or three words, since it stands under its bar. A brief says what the figures mean: where a page compares figures, one line gives the change, difference, share or ratio the reader would otherwise work out (80 to 100 is +25%).",
    "  Where the request asks to teach, explain or advise, a brief gives the accepted practice itself, concrete enough to act on (what to do, when, how to tell), never a line that only announces the topic, and never as a rule, tool or record this company has.",
    "  arrangement answers first: what shape does this content have? What happens in order goes across the page as steps; one thing against another stands as two sides; things compared on the same points are a table; a change, a ranking or parts of a whole is a chart; a thing with positions, angles or distances (a seat, a route, a floor) is a drawing; one number that says it all is a figure with its context. Only points that share no such relation are rows of text, on at most a third of the pages. Then what leads, what stands beside it, and which page turns to inverse or fill.",
    f"  signature.svg, beside it: the look's signature drawn once, one thing of the subject seen from the front as a small simple shape. The build sets it on every page at the top right, large on the cover, with the page's mark written over its middle: the step, the measure, the place, the date, at most {MARK_MAXIMUM} characters from that page's own content. One <svg viewBox=\"0 0 184 88\"> of a few path, rect, circle or polygon shapes: the outline of that thing, its largest shape class=\"solid accent\", wider than tall and clear in the middle; the others are lines, or solid with ink, support, muted, tint or paper",
)

PAGE_LINES = (
    "The pages, pages/NN.html: one <section> each, written from its outline entry alone and checked before the next is started",
    "  <h1 data-title></h1> stands empty directly in the <section>: the build writes the entry's title and sets it where every page has it. <span data-figure=\"1\"></span> stays empty: the build writes the entry's first figure with its unit, large when it stands alone and as plain text inside a sentence or a table cell. The build also adds the signature, the footer and the page number.",
    "  Every word comes from the entry's brief and is said once. A line the figure, the chart or the table already shows goes to the speaker notes, not beside it: what stands beside a chart is what it means. Few words, whole sentences.",
    "  The page's own <style> only arranges: display, flex, grid, gap, width, height, margin, position, alignment. The frame holds the margins, so everything starts on the title's left edge; text, color, lines, grounds and their padding are classes, and any other property is refused.",
    "  The block after the title takes the page's width and the height down to the foot; inside it a chart, a table, a drawing or a photo grows (flex: 1). A page whose parts end early or stand only at the left is refused: use a shape that goes across, or bring in the next fact of the brief.",
    "  One thing is largest. Give it room: unequal columns (5 to 7, 1 to 2) before equal ones, and few parts before many. The words that explain a number follow right under it. What belongs together stands closer than what does not.",
    f"  A box is as tall as what it holds. The check refuses a page that repeats the row, column or grid of boxes of the page before it or of {MAXIMUM_PAGES_PER_COMPOSITION} earlier pages.",
)

STYLE_LINES = (
    "The classes, with the sizes office check look.json lists",
    "  shape: <ol class=\"steps\"> goes across, each <li> a heading and a line; the build numbers them large, unless an item opens with its own figure-medium, such as a time (three to five items). <div class=\"sides\"> sets its two parts beside each other, tint, inverse or fill on the one that matters. <svg class=\"drawing\" viewBox=\"0 0 640 480\"> draws a thing with plain lines and circles, simple enough to be right: a shape is a line in the ink, accent marks the one part the page is about, muted is the floor or a guide, solid fills, <text x y> names a part or gives a measure",
    "  text: display (the cover title has it), title, heading, lead, body, small, label (a short line over a title or a column), figure (the one number a page is about), figure-medium (its other numbers). <h1>, <h2>, <p>, <li>, <td> and <figcaption> already have theirs; <strong> is bold",
    "  color: muted for what is secondary, accent for the one large thing that matters, accent-text and support-text for smaller words",
    "  ground: panel groups parts the way this look does, tint marks the one part that matters, inverse and fill turn a whole <section> or a block to the ink or the accent color, tag is a small filled label for one word",
    "  line: rule puts a strong line over a part, hair a thin one, rows divides the items of a <ul> or <div>: each item a heading and one line, which the build sets beside each other across the page",
    "  table: <table> is styled and its columns of numbers align by themselves; open on the table gives taller rows, total and mark on a <tr> set it apart, number aligns a cell right",
    f"  space: {', '.join(f'var(--{name}) {pixels}px' for name, pixels in SLIDE_SPACES.items())}",
)

EXAMPLE_LINES = (
    "The grammar in two pages, not arrangements to repeat",
    '  <section><p class="label">Who speaks</p><h1 data-title></h1><p class="rule small">When, and to whom</p><aside class="notes">What the presenter says.</aside></section>',
    "  A cover is no more than this: the title is read first, then one line. The second page:",
    "  <section>",
    "  <style>.parts { display: flex; gap: var(--s6); } .lead-side { width: 460px; display: flex; flex-direction: column; } .chart-side { flex: 1; display: flex; }</style>",
    "  <h1 data-title></h1>",
    '  <div class="parts">',
    '    <div class="lead-side"><span class="figure accent" data-figure="1"></span><p>What the number means.</p><p class="rule small muted" style="margin-top: auto">What it is measured against.</p></div>',
    '    <figure class="chart-side" data-chart="column" data-labels="Spring, Summer" data-values="12, 19" data-unit="t" data-highlight="Summer"></figure>',
    "  </div>",
    '  <aside class="notes">What the presenter says.</aside>',
    "  </section>",
)

ANTI_PATTERNS = (
    "a colored bar on one side or on top of a part, decorative shapes, short lines or corner blocks",
    "every page as rows or boxes with a bold subtitle and a sentence; a different color per item; a text centred on a page that hangs from the left",
    "an abbreviation, a label or a word set large in the place of a figure",
    "one row whose figures mix measures (a share beside a price beside a count); a chart that sets two measures, such as revenue and profit, side by side as bars of one series",
    "two lines that say the same thing, such as a subtitle restating the chart's caption",
    "a grey box standing in for a photo; emoji",
)


def guide_preamble() -> list[str]:
    return ["", "Next, run office guide design: it gives the outline, the pages and their classes, and the photos and logo the deck can use."]


def design_text() -> str:
    ensure_prepared()
    preparation = prepare_deck()
    sections = (OUTLINE_LINES, PAGE_LINES, STYLE_LINES, EXAMPLE_LINES, anti_pattern_lines(), logo_lines(preparation), image_lines(preparation))
    return "\n\n".join("\n".join(section) for section in sections)


def anti_pattern_lines() -> list[str]:
    return ["Avoid", *(f"  {pattern}" for pattern in ANTI_PATTERNS)]


def logo_lines(preparation: DeckPreparation) -> list[str]:
    logo = preparation.logo
    if logo is None:
        return ["Logo: none is known for this company; the deck goes without one."]
    kind = "transparent background" if logo.has_transparency else "its own opaque background"
    return [f"Logo: {logo.width}x{logo.height}, {kind}. The build places it on the cover and the closing page, in a corner no text covers; write no <img data-logo>."]


def image_lines(preparation: DeckPreparation) -> list[str]:
    dropped = [f"  not readable from here, so not listed: {path}" for path in preparation.unreadable_images]
    if not preparation.images:
        return ["Photos: none. Type, color, charts, tables and drawings carry the pages.", *dropped]
    return [
        "Photos the requester can use: use one large where it shows the deck's subject, on the cover and on at least one content page, and skip one that does not. A caption or a fact about a photo comes only from its title, its summary or the request.",
        *(image_line(image) for image in preparation.images),
        *dropped,
    ]


def image_line(image: dict) -> str:
    facts = [f"{image['width']}x{image['height']}", image.get("source", ""), image.get("folder", ""), image.get("date", "")]
    described = ": ".join(part for part in (image.get("title", ""), image.get("summary", "")) if part)
    return f"  {image['path']} ({', '.join(fact for fact in facts if fact)}){' ' + described if described else ''}"
