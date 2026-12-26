# Outline guidance adapted from GenOffice packages/pipelines/src/slides/guides/design.md (Apache-2.0, Copyright 2026 Mainfunc, Inc.); see NOTICE.
from __future__ import annotations

from deck.compose.forms import CHART_LABELS, CHART_SERIES, FORMS, SHOWS, TABLE_COLUMNS, TABLE_ROWS, TEXT_LIMITS
from deck.deck_preparation import DeckPreparation, ensure_prepared, prepare_deck


DESIGN_TOPIC = "design"

OUTLINE_LINES = (
    "The outline, outline.json: the whole deck. You say what each page holds; the build places it, sizes it and colors it. There are no page files.",
    '  {"pages": [{"title": "...", "lead": "...", "meta": "..."}, {"title": "...", "points": [...]}, {"title": "...", "chart": {...}}]}',
    "  Every figure, name and claim comes from the request or its attachments, or is calculated from their figures; leave out what they do not state. Where the request asks to teach, explain or advise, write the accepted practice itself: what to do, when, how to tell.",
    "  Write for someone who was not in the room. For each page, find what this audience would ask about its facts: the title answers it and says what the facts of the page come to together; the body is what that answer rests on, in whole sentences, and not the title once more. Each page adds what the pages before it did not say.",
    "  The request gives raw figures. Work out the one this audience weighs: what it comes to for one person or one unit, what is left for them to pay, how soon it pays back, how far the goal still is. Show it beside the figures it comes from.",
    f"  title: a sentence that says what the page proves, at most {TEXT_LIMITS['title']}.",
    "  lead: optional, one sentence that adds what the title cannot hold: the period, the basis, the reason. Leave it out where the title and the body already say it.",
    "  caveat: optional, one sentence: a limit, an assumption, how a number was measured.",
    "  notes: optional, what the speaker says beyond the page; only when the deck is presented aloud.",
    '  The first page is the cover: title names the subject, lead says what the deck settles, "meta" says who and when. It has no body.',
    "  A doubt this audience will raise, or the case where things go worse, gets a page of its own: the title is the answer, the lead is the doubt as they would ask it, and the body is what is done about it.",
    "  The last page is what this audience takes away. Where they decide or act, the asks, with the date and whom to reach; where they learn, the rules to keep, together on one page; where they are informed, what comes next.",
    '  space: the name of something this page needs and you cannot draw, for the person to add by hand: a QR code people scan, a signature, a photo still to come. The build leaves a marked square beside points, figures, steps or asks.',
)
FORM_LINES = {
    "points": ('[{"head": "Returns", "text": "Tools go back the same day, so the next booking never waits and nobody has to phone round the village."}]', "things said side by side. head names the point in a few words; text tells it in one or two whole sentences: the fact, then what follows from it for this audience, out of what the request gives: how it is done, what it compares with, what comes next. A head that already holds the fact leaves its text only the same to say again. A short thing that needs no telling, such as what to bring, is a head alone, also beside points that have a text."),
    "figures": ('[{"value": "about 61%", "label": "seats sold", "text": "Four seats in ten stay empty on an ordinary night."}, {"value": "1,180", "label": "seats in the hall"}]', "amounts this audience weighs: how many, how much, what share, how much more. A year, a date, a room or a count of two or three kinds is a word in a sentence, not a figure. The one the title names is set largest, so that is the answer and never the old value. value is one number with its unit, as it is read; label names what it measures; text only where it adds something: what the number stands against, what it was worked out from. One figure alone fills its page."),
    "table": ('{"columns": ["...", "..."], "rows": [["...", "..."]], "total": ["...", "..."], "mark": "...", "choice": "...", "reading": "..."}', f"things compared on the same points, in numbers or in words, and every list of amounts: {TABLE_COLUMNS} columns, {TABLE_ROWS} rows. Alternatives to choose among are the columns, and the points the choice turns on are the rows, each with what it means for the one who chooses. Write each cell as it is read, with its unit; the build aligns numbers and moves a shared unit into the head. Optional: total, the row that adds up; mark, the first cell of the row the title is about; choice, the head of the column the deck recommends among the others; reading, what the rows add up to."),
    "chart": (f'{{"shows": "{SHOWS[0]}", "unit": "km", "labels": ["..."], "series": [{{"name": "...", "values": [1, 2, 3]}}], "highlight": "...", "reading": "..."}}', f"{CHART_LABELS} values, in {CHART_SERIES} series, whose shape is the point. shows is change (over time), ranking, or share (parts of a whole); the build picks the chart. unit is what stands right after each number. highlight is the label the title is about. reading is the one thing to take from the shape, in plain words, and what it means for this audience. It repeats none of the values, which the chart shows already; it gives what they add up to: the drop, the gap, the share. With nothing to add, use a table. Two values are figures."),
    "steps": ('[{"when": "10 March", "head": "Book the hall", "text": "The deposit comes back until April."}]', "acts or events that follow one another. A start, a length and an end are no steps but figures. head is the act; text, who does it, how, or what shows it is done. when is a date, a time or a duration, on each step that has one: the build numbers steps when none has."),
    "drawing": ('{"links": [["from", "to"]], "accent": "...", "reading": "..."}', 'one of three. What leads to what is links, with a branch or a return. Places or moments at measured distances are "positions": [{"label": "...", "at": 4.2}] with a "unit". A thing really built in layers, cut open to show what lies on what, is "layers": [{"head": "...", "text": "...", "size": 4}], from the top down, or with "cut": "round" from the outside in; size is a thickness that is known, with its "unit", on every layer or on none. Four things of one kind are points and never layers. accent is the one part the page is about.'),
    "asks": ('[{"head": "Approve the move by 14 January", "text": "The hall holds the date until then."}]', "what this audience is asked to decide or do, usually on the last page. head is the act itself; text, what it takes: the date, the number to call, the place, the cost, what happens next."),
}
CLOSING_LINES = (
    "Say each thing once on a page. Write a name and a number the same way on every page; a chart's series keeps one color through the deck.",
    "The check answers with what it refused and why. PAGE_TOO_FULL names a page that holds more than fits: shorten the text it names, or move a part to a page of its own.",
)


def guide_preamble() -> list[str]:
    return ["", "Next, run office guide design: it gives the outline, its seven forms, and the photos and logo the deck can use."]


def design_text() -> str:
    ensure_prepared()
    preparation = prepare_deck()
    sections = (OUTLINE_LINES, form_lines(), CLOSING_LINES, logo_lines(preparation), image_lines(preparation))
    return "\n\n".join("\n".join(section) for section in sections)


def form_lines() -> list[str]:
    lines = [f"One body per page, by the kind of thing the page holds. A head holds {TEXT_LIMITS['head']}, a text {TEXT_LIMITS['text']}, a label {TEXT_LIMITS['label']}, a cell {TEXT_LIMITS['cell']}, a reading {TEXT_LIMITS['reading']}. No fact of the request is left out to make the parts of a page alike: one may have a text and the next none."]
    for name, (shape, meaning) in FORM_LINES.items():
        count = f"{FORMS[name].count} " if FORMS[name].count else ""
        lines += [f'  "{name}": {shape}', f"    {count}{meaning}"]
    return lines


def logo_lines(preparation: DeckPreparation) -> list[str]:
    logo = preparation.logo
    if logo is None:
        return ["Logo: none is known for this company; the deck goes without one."]
    kind = "transparent background" if logo.has_transparency else "its own opaque background"
    return [f"Logo: {logo.width}x{logo.height}, {kind}. The build places it on the cover and the closing page, in a corner no text covers."]


def image_lines(preparation: DeckPreparation) -> list[str]:
    dropped = [f"  not readable from here, so not listed: {path}" for path in preparation.unreadable_images]
    if not preparation.images:
        return ["Photos: none. The deck goes without them.", *dropped]
    return [
        'Photos the requester can use: a page shows one with "photo": "<listed path>", the cover, or a page of points or figures. Use one where it shows the deck\'s subject, each photo once, and skip one that does not. A fact about a photo comes only from its title, its summary or the request.',
        *(image_line(image) for image in preparation.images),
        *dropped,
    ]


def image_line(image: dict) -> str:
    facts = [f"{image['width']}x{image['height']}", image.get("source", ""), image.get("folder", ""), image.get("date", "")]
    described = ": ".join(part for part in (image.get("title", ""), image.get("summary", "")) if part)
    return f"  {image['path']} ({', '.join(fact for fact in facts if fact)}){' ' + described if described else ''}"
