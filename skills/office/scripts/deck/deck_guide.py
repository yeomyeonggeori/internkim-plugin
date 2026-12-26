# Outline guidance adapted from GenOffice packages/pipelines/src/slides/guides/design.md (Apache-2.0, Copyright 2026 Mainfunc, Inc.); see NOTICE.
from __future__ import annotations

from deck.compose.forms import CHART_LABELS, CHART_SERIES, FORMS, SHOWS, TABLE_COLUMNS, TABLE_ROWS, TEXT_LIMITS
from deck.deck_preparation import DeckPreparation, ensure_prepared, prepare_deck


DESIGN_TOPIC = "design"
LIMITED_FIELDS = ("head", "text", "label", "cell", "reading")

OUTLINE_LINES = (
    "outline.json is the whole deck: you say what each page holds, and the build places, sizes and colors it.",
    '  {"pages": [{"title": "...", "lead": "...", "meta": "..."}, {"title": "...", "points": [...]}, {"title": "...", "chart": {...}}]}',
    "  Every figure, name and claim comes from the request or its attachments, or is calculated from their figures; leave out what they do not state. Where the request asks to teach, explain or advise, write the accepted practice itself: what to do, when, how to tell.",
    "  Write for someone who was not in the room. Find what this audience would ask about a page's facts: the title answers it and says what those facts come to together; the body is what the answer rests on, in whole sentences. Each page adds to the pages before it.",
    "  Raw figures are not yet an answer. Work out the one this audience weighs, such as what it comes to for one person, what is left to pay or how soon it pays back, and show it beside the figures it comes from.",
    f"  title: a sentence that says what the page proves, at most {TEXT_LIMITS['title']}.",
    "  lead: optional, one sentence with what the title cannot hold: the period, the basis, the reason.",
    "  caveat: optional, one sentence: a limit, an assumption, how a number was measured, which rows of the data it leaves out because a value is missing there. Leave the same rows out on every page.",
    "  notes: optional, what the speaker adds, only for a deck presented aloud.",
    '  The first page is the cover and has no body: title names the subject, lead says what the deck settles, "meta" says who and when.',
    "  A doubt this audience will raise, or the case where things go worse, gets a page of its own: the lead is the doubt as they would ask it, the title is the answer, and the body is what is done about it.",
    "  The last page is what they take away: where they decide or act, the asks, with the date and whom to reach; where they learn, the rules to keep; where they are informed, what comes next.",
    '  "seconds": 20 beside "pages" says how long each slide stays, only where the request does: the deck then moves on by itself.',
    "  A page read from far away, on a screen that loops by itself or by people the request says need large text, is a title and two to four heads of a few words; a text stands only under the head that needs it, for an exception, a date or whom to ask. The build sets everything large, leaves out the foot and lets a loop run.",
    "  space: the name of something this page needs and you cannot draw, for the person to add by hand: a QR code people scan, a signature, a photo still to come. The build leaves a marked square beside points, figures, steps or asks.",
)
FORM_LINES = {
    "points": ('[{"head": "Returns", "text": "Tools go back the same day, so the next booking never waits and nobody has to phone round the village."}]', "things said side by side. head names the point in a few words, and is read first and largest: where the thing itself is that short, such as words someone says, a rule or a date, the head is the thing and not a name for it. text tells it in one or two whole sentences: the fact, then what follows from it for this audience, from what the request gives: how it is done, what it compares with, what comes next. A head that holds the whole fact leaves its text nothing to add. A thing that needs no telling, such as what to bring, is a head alone, also beside points with a text."),
    "figures": ('[{"value": "about 61%", "label": "seats sold", "text": "Four seats in ten stay empty on an ordinary night."}, {"value": "1,180", "label": "seats in the hall"}]', "amounts this audience weighs: how many, how much, what share. A year, a date, a room or a count of two or three kinds belongs in a sentence. The one the title names is set largest, so the title names the answer and never the old value. value is one number with its unit; label, what it measures; text, only what the number stands against or was worked out from. One figure alone fills its page."),
    "table": ('{"columns": ["...", "..."], "rows": [["...", "..."]], "total": ["...", "..."], "mark": "...", "choice": "...", "reading": "..."}', f"things compared on the same points, in numbers or words, and every list of amounts: {TABLE_COLUMNS} columns, {TABLE_ROWS} rows. The build carries a table longer than its page on to further slides, and each of them counts. Alternatives to choose among are the columns; the points the choice turns on are the rows, each with what it means for the one who chooses. Write each cell as it is read, with its unit; the build aligns numbers and moves a shared unit into the head. Optional: total, the row that adds up; mark, the first cell of the row the title is about; choice, the head of the column the deck recommends; reading, what the rows add up to."),
    "chart": (f'{{"shows": "{SHOWS[0]}", "unit": "km", "labels": ["..."], "series": [{{"name": "...", "values": [1, 2, 3]}}], "highlight": "...", "reading": "..."}}', f"{CHART_LABELS} values, in {CHART_SERIES} series, whose shape is the point. shows is change (over time), ranking, or share (parts of a whole). unit stands right after every number, so all series are amounts in that one unit; another measure is another chart. highlight is the label the title is about. reading says in plain words what the shape means for this audience and what the values add up to, the drop, the gap, the share, and repeats none of them. With nothing to add, use a table. Two values are figures."),
    "steps": ('[{"when": "10 March", "head": "Book the hall", "text": "The deposit comes back until April."}]', "acts or events that follow one another; a start, a length and an end are figures. head is the act; text, who does it, how, or what shows it is done. when is a date, a time or a duration, on each step that has one; the build numbers steps when none has."),
    "drawing": ('{"links": [["from", "to"]], "accent": "...", "reading": "..."}', 'one of three. links: what leads to what, with a branch or a return. "positions": [{"label": "...", "at": 4.2}] with a "unit": places or moments at measured distances. "layers": [{"head": "...", "text": "...", "size": 4}]: a thing really built in layers, cut open, from the top down, or with "cut": "round" from the outside in; size is a known thickness, with its "unit", on every layer or on none. Four things of one kind are points, never layers. accent is the one part the page is about.'),
    "asks": ('[{"head": "Approve the move by 14 January", "text": "The hall holds the date until then."}]', "things this audience is asked to decide or do. head is the act itself; text, what it takes: the date, the number to call, the place, the cost, what happens next."),
}
CLOSING_LINES = ("Say each thing once on a page, and never the title again under it. Write a name and a number the same way on every page.",)


def guide_preamble() -> list[str]:
    return ["", "Next, run office guide design: it gives the outline, its seven forms, and the photos and logo the deck can use."]


def design_text() -> str:
    ensure_prepared()
    preparation = prepare_deck()
    sections = (OUTLINE_LINES, form_lines(), CLOSING_LINES, logo_lines(preparation), image_lines(preparation))
    return "\n\n".join("\n".join(section) for section in sections)


def form_lines() -> list[str]:
    most = ", ".join(f"{TEXT_LIMITS[name].latin} or {TEXT_LIMITS[name].korean} in a {name}" for name in LIMITED_FIELDS)
    lines = [f"One body per page, by the kind of thing it holds. At most, in Latin or Korean characters: {most}. Never leave out a fact of the request to make the parts of a page alike: one may have a text and the next none."]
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
