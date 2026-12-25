# Outline, page and anti-pattern guidance adapted from GenOffice packages/pipelines/src/slides/guides/design.md (Apache-2.0, Copyright 2026 Mainfunc, Inc.); see NOTICE.
from __future__ import annotations

from deck.composition import MAXIMUM_PAGES_PER_COMPOSITION
from deck.deck_preparation import DeckPreparation, ensure_prepared, prepare_deck
from deck.outline import PAGE_TYPES
from look.variables import SLIDE_SPACES


DESIGN_TOPIC = "design"

OUTLINE_LINES = (
    "The outline, outline.json: the content of every page before any page exists",
    '  {"core_hook": "one sentence with tension, a number or a counter-intuitive contrast", "pages": [{"title": "...", "type": "cover", "brief": ["what goes on the page, one fact per line, with the real figures"], "figures": [{"label": "what it measures", "value": "64", "unit": "곳"}], "photos": ["<listed path>"], "arrangement": "how this page stands"}]}',
    f"  type is {', '.join(PAGE_TYPES)}; the first page is the cover and the last the closing page. Every figure and name comes from the request or its attachments, or is calculated from their figures; leave out what they do not state.",
    '  figures holds every number the page shows large or charts, each with its unit as the request states it ("" only for a bare count); a figure of a chart with several series adds "series": "<series name>", and one the request states loosely keeps the word before it as "qualifier": "about" (under, up to, 약) and a word after it in the unit ("건 이상").',
    "  title is a sentence that says what the page proves, short enough for two lines (about 40 Korean or 60 Latin characters); the cover's names the subject in a few words. A figure's label is two or three words, since it stands under its bar. A brief says what the figures mean: where a page compares figures, one line gives the change, difference, share or ratio the reader would otherwise work out (80 to 100 is +25%).",
    "  Where the request asks to teach, explain or advise, a brief gives the accepted practice itself, concrete enough to act on (what to do, when, how to tell), never a line that only announces the topic, and never as a rule, tool or record this company has.",
    "  arrangement says in your own words what leads the page, what stands beside or under it and what reaches the foot. It follows the content and changes from page to page: one large figure with its context, a chart beside its reading, an open table, columns under rules, a numbered sequence, a photo that fills one side, a turning point on inverse or fill.",
)

PAGE_LINES = (
    "The pages, pages/NN.html: one <section> each, written from its outline entry alone and checked before the next is started",
    "  <h1 data-title></h1> stays empty: the build writes the entry's title. <span data-figure=\"1\"></span> stays empty: the build writes the entry's first figure with its unit, large when it stands alone and as plain text inside a sentence or a table cell. The build also adds the footer and the page number.",
    "  Every word comes from the entry's brief and is said once. A line the figure, the chart or the table already shows goes to the speaker notes, not beside it: what stands beside a chart is what it means. Few words, whole sentences.",
    "  The page's own <style> only arranges: display, flex, grid, gap, width, height, margin, position, alignment. The frame holds the margins, so everything starts on the title's left edge; text, color, lines, grounds and their padding are classes, and any other property is refused.",
    "  A page hangs from two lines, the title at the top and the foot at the bottom. The block after the title takes the height between them; inside it a chart, a table or a photo grows, and text keeps its size, so a short column sets a second group (the context, the next step) on the foot line with margin-top: auto and leaves the space between open.",
    "  A page has one thing that is largest. Give it room: unequal columns (5 to 7, 1 to 2) before equal ones, and few parts before many. The words that explain a number follow right under it, aligned left.",
    f"  A box is as tall as what it holds. Equal boxes in a row are one arrangement among many: the check refuses a page that repeats the row, column or grid of the page before it or of {MAXIMUM_PAGES_PER_COMPOSITION} earlier pages.",
)

STYLE_LINES = (
    "The classes, with the sizes office check look.json lists",
    "  text: display (the cover title has it), title, heading, lead, body, small, label (a short line over a title or a column), figure (the one number a page is about), figure-medium (its other numbers). <h1>, <h2>, <p>, <li>, <td> and <figcaption> already have theirs; <strong> is bold",
    "  color: muted for what is secondary, accent for the one large thing that matters, accent-text and support-text for smaller words",
    "  ground: panel groups parts the way this look does, tint marks the one part that matters, inverse and fill turn a whole <section> or a block to the ink or the accent color, tag is a small filled label for one word on a page",
    "  line: rule puts a strong line over a part, hair a thin one, rows divides the items of a <ul>, <ol> or <div>: points to remember are rows, each with its name as heading and a line of body",
    "  table: <table> is styled and its columns of numbers align by themselves; open on the table gives taller rows, total and mark on a <tr> set it apart, number aligns a cell right",
    f"  space: {', '.join(f'var(--{name}) {pixels}px' for name, pixels in SLIDE_SPACES.items())}",
)

EXAMPLE_LINES = (
    "The grammar in two pages, not arrangements to repeat",
    '  <section><p class="label">Who speaks</p><h1 data-title></h1><p class="rule small">When, and to whom</p><aside class="notes">What the presenter says.</aside></section>',
    "  A cover is no more than this: its title stands large at the foot, over one line. The second page:",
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
    "every page as a row of boxes with a bold subtitle and a sentence; a different color per item",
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
        return ["Photos: none. Type, color, charts and tables carry the pages.", *dropped]
    return [
        "Photos the requester can use: use one large where it shows the deck's subject, on the cover and on at least one content page, and skip one that does not. A caption or a fact about a photo comes only from its title, its summary or the request.",
        *(image_line(image) for image in preparation.images),
        *dropped,
    ]


def image_line(image: dict) -> str:
    facts = [f"{image['width']}x{image['height']}", image.get("source", ""), image.get("folder", ""), image.get("date", "")]
    described = ": ".join(part for part in (image.get("title", ""), image.get("summary", "")) if part)
    return f"  {image['path']} ({', '.join(fact for fact in facts if fact)}){' ' + described if described else ''}"
