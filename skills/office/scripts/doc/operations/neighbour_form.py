from __future__ import annotations

import copy
from dataclasses import dataclass
import re

from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from core.numerals import GANADA
from core.run_replacement import joined_text
from doc.blocks.word_styles import has_look
from doc.model.body import PARAGRAPH_TAG, TABLE_TAG, element_text, heading_level, is_list_item, paragraph_runs
from doc.operations.editing import DocxEditing


LEADING_MARK = re.compile(rf"[(\[]?(?:[^\W\d_]+[^\S\n]?)?(?:\d+(?:[.-]\d+)*|[①-⑳Ⅰ-Ⅻ]|(?<![^\W\d_])[A-Z{GANADA}](?=[.)]))[^\W\d_]*[.):]?")
COUNTS = ((re.compile(r"\d+"), "0"), (re.compile("[①-⑳]"), "①"), (re.compile("[Ⅰ-Ⅻ]"), "Ⅰ"), (re.compile("[A-Z](?=[.)])"), "A"), (re.compile(f"[{GANADA}](?=[.)])"), "가"))
CLOSING_MARKS = ")]】〉》:：.—"
PARAGRAPH_PROPERTIES_LEFT = tuple(map(qn, ("w:sectPr", "w:pageBreakBefore", "w:pPrChange", "w:rPr")))
EMPHASIS = {qn(f"w:{name}") for name in ("b", "bCs", "i", "iCs")}


@dataclass(frozen=True)
class Form:
    head: str
    head_properties: object
    properties: object


def settle_written(editing: DocxEditing) -> list:
    written = [element for element in editing.written if element.getparent() is not None]
    take_neighbours_form(editing, [element for element in written if id(element) not in editing.styled])
    return [element for element in written if stays_with_its_table(editing, element)]


def stays_with_its_table(editing: DocxEditing, element) -> bool:
    introducing = [paragraph for paragraph in text_paragraph(editing, element) if introduces_a_table(paragraph)]
    for paragraph in introducing:
        paragraph.paragraph_format.keep_with_next = True
    return bool(introducing)


def take_neighbours_form(editing: DocxEditing, written: list) -> None:
    if has_look(editing.document):
        return
    order = {id(element): place for place, element in enumerate(editing.document.element.body)}
    originals = [paragraph for element in editing.elements if id(element) in order for paragraph in text_paragraph(editing, element)]
    for element in written:
        for paragraph in text_paragraph(editing, element):
            model = nearest(paragraph, alike(paragraph, originals), order)
            if model is not None:
                take_form(paragraph, model)


def text_paragraph(editing: DocxEditing, element) -> list[Paragraph]:
    if element.tag != PARAGRAPH_TAG or not element_text(element).strip():
        return []
    paragraph = Paragraph(element, editing.document._body)
    return [] if is_list_item(paragraph) else [paragraph]


def alike(paragraph: Paragraph, originals: list[Paragraph]) -> list[Paragraph]:
    mark = mark_kind(paragraph.text)
    marked = [original for original in originals if mark and mark_kind(original.text) == mark]
    if marked or heading_level(paragraph) is not None:
        return marked
    unmarked = [original for original in originals if heading_level(original) is None and not mark_kind(original.text)]
    if introduces_a_table(paragraph):
        return [original for original in unmarked if introduces_a_table(original)]
    return [original for original in unmarked if not introduces_a_table(original) and is_bold(original) == is_bold(paragraph)]


def nearest(paragraph: Paragraph, candidates: list[Paragraph], order: dict[int, int]) -> Paragraph | None:
    place = order[id(paragraph._p)]
    return min(candidates, key=lambda candidate: abs(order[id(candidate._p)] - place), default=None)


def mark_kind(text: str) -> str:
    mark = LEADING_MARK.match(text.strip())
    kind = mark[0] if mark else ""
    for count, sign in COUNTS:
        kind = count.sub(sign, kind)
    return kind


def introduces_a_table(paragraph: Paragraph) -> bool:
    following = paragraph._p.getnext()
    return following is not None and following.tag == TABLE_TAG


def is_bold(paragraph: Paragraph) -> bool:
    return all(run.bold for run in paragraph_runs(paragraph) if run.text.strip())


def take_form(paragraph: Paragraph, model: Paragraph) -> None:
    take_paragraph_properties(paragraph, model)
    form = form_of(model)
    runs = paragraph_runs(paragraph)
    end = head_end(form.head, joined_text(runs)) if form.head else 0
    offset = 0
    for run in runs:
        length = len(run.text)
        if offset < end < offset + length:
            take_run_properties(split_off(run, end - offset), form.properties)
        take_run_properties(run, form.head_properties if offset < end else form.properties)
        offset += length


def take_paragraph_properties(paragraph: Paragraph, model: Paragraph) -> None:
    own = paragraph._p.get_or_add_pPr()
    kept = [child for child in own if child.tag == qn("w:rPr")]
    for child in list(own):
        own.remove(child)
    taken = [copy.deepcopy(child) for child in model._p.pPr if child.tag not in PARAGRAPH_PROPERTIES_LEFT] if model._p.pPr is not None else []
    own.extend([*taken, *kept])


def form_of(model: Paragraph) -> Form:
    segments: list[tuple[str, object]] = []
    for run in paragraph_runs(model):
        properties = run._r.rPr
        if segments and written_as(segments[-1][1]) == written_as(properties):
            segments[-1] = (segments[-1][0] + run.text, properties)
        elif run.text:
            segments.append((run.text, properties))
    if len(segments) < 2:
        return Form("", None, segments[0][1] if segments else None)
    (head, head_properties), *rest = segments
    return Form(head, head_properties, max(rest, key=lambda segment: len(segment[0]))[1])


def written_as(properties) -> list[tuple]:
    return [(child.tag, sorted(child.attrib.items())) for child in properties] if properties is not None else []


def head_end(model_head: str, text: str) -> int:
    head = model_head.rstrip()
    mark, model_mark = LEADING_MARK.match(text), LEADING_MARK.match(head)
    if mark and model_mark and model_mark[0] == head:
        return mark.end()
    return text.find(head[-1]) + 1 if head[-1:] and head[-1] in CLOSING_MARKS else 0


def split_off(run: Run, position: int) -> Run:
    text, rest = run.text, copy.deepcopy(run._r)
    run._r.addnext(rest)
    run.text = text[:position]
    following = Run(rest, run._parent)
    following.text = text[position:]
    return following


def take_run_properties(run: Run, properties) -> None:
    own = run._r.rPr
    if own is not None and any(child.tag not in EMPHASIS for child in own):
        return
    is_bold, is_italic = run.bold, run.italic
    if own is not None:
        run._r.remove(own)
    if properties is not None:
        run._r.insert(0, copy.deepcopy(properties))
    run.bold, run.italic = is_bold or run.bold, is_italic or run.italic
