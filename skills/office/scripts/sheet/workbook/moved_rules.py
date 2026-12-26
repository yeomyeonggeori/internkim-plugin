from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from copy import copy

from openpyxl.formatting.formatting import ConditionalFormattingList
from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries
from openpyxl.worksheet.cell_range import CellRange, MultiCellRange

from sheet.formulas.references import COLUMN_AXIS, REFERENCE_ERROR, ROW_AXIS, End, Shift, formula_references, parse_end, rebuild_reference, reference_parts, rewrite_formula, same_sheet, shift_reference, shift_single, unquote_sheet_name


Origin = tuple[int, int]


def origin_of(ranges: Iterable[str]) -> Origin:
    return min((min_row, min_column) for min_column, min_row, _, _ in map(range_boundaries, ranges))


def origin_cell(ranges: Iterable[str]) -> str:
    row, column = origin_of(ranges)
    return f"{get_column_letter(column)}{row}"


def shifted_ranges(ranges: Iterable[str], shift: Shift) -> list[str]:
    return [shifted for text in ranges if (shifted := shift_reference(text, shift.sheet, shift)) != REFERENCE_ERROR]


def shifted_rule_formula(formula: str, host_sheet: str, before: Origin, after: Origin, shift: Shift) -> str:
    return rewrite_formula("=" + formula, lambda reference: shifted_from_origin(reference, host_sheet, before, after, shift))[1:]


def shifted_from_origin(reference: str, host_sheet: str, before: Origin, after: Origin, shift: Shift) -> str:
    parts = reference_parts(reference)
    if parts is None or len(parts) > 2:
        return reference
    target = unquote_sheet_name(parts[0].prefix) if parts[0].prefix is not None else host_sheet
    ends = [parse_end(part.rest) for part in parts]
    follows = [end is not None and end.index(shift.axis) is not None and not is_fixed(end, shift.axis) for end in ends]
    if not same_sheet(target, shift.sheet) or not same_sheet(host_sheet, shift.sheet) or not any(follows):
        return shift_reference(reference, host_sheet, shift)
    axis = 0 if shift.axis == ROW_AXIS else 1
    moved = [end.moved(shift.axis, end.index(shift.axis) + after[axis] - before[axis]) if follow else shifted_end(end, shift, is_last=position > 0) for position, (end, follow) in enumerate(zip(ends, follows))]
    return REFERENCE_ERROR if any(end is None or (end.index(shift.axis) or 1) < 1 for end in moved) else rebuild_reference(parts, moved)


def is_fixed(end: End, axis: str) -> bool:
    return end.column_absolute if axis == COLUMN_AXIS else end.row_absolute


def shifted_end(end: End, shift: Shift, is_last: bool) -> End | None:
    index = end.index(shift.axis)
    if index is None:
        return end
    moved = shift_single(index, shift)
    return end.moved(shift.axis, shift.at - is_last if moved is None else moved)


def rule_formulas(rule) -> Iterator[tuple[object, str]]:
    for holder in (rule.colorScale, rule.dataBar, rule.iconSet):
        for value in holder.cfvo if holder is not None else ():
            if isinstance(value.val, str) and parse_number(value.val) is None:
                yield value, "val"


def parse_number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def rewrite_rule(rule, rewrite: Callable[[str], str]) -> None:
    rule.formula = [rewrite(formula) for formula in rule.formula or []]
    for holder, name in rule_formulas(rule):
        setattr(holder, name, rewrite(getattr(holder, name)))


def rewrite_validation(validation, rewrite: Callable[[str], str]) -> None:
    for name in ("formula1", "formula2"):
        formula = getattr(validation, name)
        if formula and not formula.startswith('"'):
            setattr(validation, name, rewrite(formula))


def range_texts(ranges) -> list[str]:
    return [str(cells) for cells in ranges.ranges]


def shift_rules(worksheet, shift: Shift) -> None:
    rebuilt = ConditionalFormattingList()
    for formatting in worksheet.conditional_formatting:
        for rule in formatting.rules:
            for ranges, rewrite in moved_with(range_texts(formatting.sqref), list(rule.formula or []), worksheet.title, shift):
                piece = copy(rule)
                rewrite_rule(piece, rewrite)
                rebuilt.add(" ".join(ranges), piece)
    worksheet.conditional_formatting = rebuilt


def shift_validations(worksheet, shift: Shift) -> None:
    kept = []
    for validation in worksheet.data_validations.dataValidation:
        formulas = [formula for formula in (validation.formula1, validation.formula2) if formula]
        for ranges, rewrite in moved_with(range_texts(validation.sqref), formulas, worksheet.title, shift):
            piece = copy(validation)
            rewrite_validation(piece, rewrite)
            piece.sqref = MultiCellRange(" ".join(ranges))
            kept.append(piece)
    worksheet.data_validations.dataValidation = kept


def moved_with(ranges: list[str], formulas: list[str], title: str, shift: Shift) -> list[tuple[list[str], Callable[[str], str]]]:
    if not same_sheet(title, shift.sheet):
        return [(piece, read_from(origin_cell(ranges), origin_cell(piece), shift)) for piece in cut_ranges(ranges, shift.axis, crossings(ranges, formulas, shift))]
    if not reads_beside_itself(formulas, shift):
        moved = shifted_ranges(ranges, shift)
        return [(moved, follow(ranges, ranges, moved, title, shift))] if moved else []
    cuts = {shift.at} if shift.is_insert else {shift.at, shift.last_removed + 1}
    pieces = [(piece, shifted_ranges(piece, shift)) for piece in cut_ranges(ranges, shift.axis, cuts)]
    kept = [(moved, follow(ranges, piece, moved, title, shift)) for piece, moved in pieces if moved]
    return [(over_inserted(kept[0][0], shift), kept[0][1]), *kept[1:]] if shift.is_insert and len(kept) > 1 else kept


def follow(ranges: list[str], piece: list[str], moved: list[str], title: str, shift: Shift) -> Callable[[str], str]:
    origin, start = origin_cell(ranges), origin_cell(piece)
    before, after = origin_of(piece), origin_of(moved)
    return lambda formula: shifted_rule_formula(Translator("=" + formula, origin=origin).translate_formula(start)[1:], title, before, after, shift)


def reads_beside_itself(formulas: list[str], shift: Shift) -> bool:
    references = [reference_parts(reference) or [] for formula in formulas for reference in formula_references("=" + formula)]
    beside = [parse_end(part.rest) for parts in references if parts and parts[0].prefix is not None and not same_sheet(unquote_sheet_name(parts[0].prefix), shift.sheet) for part in parts]
    return any(end is not None and end.index(shift.axis) is not None and not is_fixed(end, shift.axis) for end in beside)


def over_inserted(ranges: list[str], shift: Shift) -> list[str]:
    axis = 3 if shift.axis == ROW_AXIS else 2
    reached = []
    for text in ranges:
        bounds = list(range_boundaries(text))
        bounds[axis] += shift.removed if bounds[axis] == shift.at - 1 else 0
        reached.append(range_text(bounds))
    return reached


def range_text(bounds: list[int]) -> str:
    return f"{get_column_letter(bounds[0])}{bounds[1]}:{get_column_letter(bounds[2])}{bounds[3]}"


def read_from(origin: str, destination: str, shift: Shift) -> Callable[[str], str]:
    return lambda formula: rewrite_formula(Translator("=" + formula, origin=origin).translate_formula(destination), lambda reference: shift_reference(reference, "", shift))[1:]


def crossings(ranges: list[str], formulas: list[str], shift: Shift) -> set[int]:
    origin = origin_of(ranges)[0 if shift.axis == ROW_AXIS else 1]
    edges = (shift.at,) if shift.is_insert else (shift.at, shift.last_removed + 1)
    parts = [part for formula in formulas for reference in formula_references("=" + formula) for part in sheet_parts(reference, shift.sheet)]
    ends = [end for end in map(parse_end, parts) if end is not None and end.index(shift.axis) is not None and not is_fixed(end, shift.axis)]
    return {edge - end.index(shift.axis) + origin for end in ends for edge in edges}


def sheet_parts(reference: str, sheet: str) -> list[str]:
    parts = reference_parts(reference) or []
    is_read = parts and parts[0].prefix is not None and same_sheet(unquote_sheet_name(parts[0].prefix), sheet)
    return [part.rest for part in parts] if is_read else []


def cut_ranges(ranges: list[str], axis: str, cuts: set[int]) -> list[list[str]]:
    pieces: dict[int, list[str]] = {}
    for text in ranges:
        bounds = list(range_boundaries(text))
        first, last = (1, 3) if axis == ROW_AXIS else (0, 2)
        end = bounds[last]
        starts = sorted({bounds[first], *(cut for cut in cuts if bounds[first] < cut <= end)})
        for start, following in zip(starts, [*starts[1:], end + 1]):
            bounds[first], bounds[last] = start, following - 1
            pieces.setdefault(sum(cut <= start for cut in cuts), []).append(range_text(bounds))
    return list(pieces.values())


def paste_rules(source, target, bounds: tuple[int, int, int, int], offset: tuple[int, int]) -> None:
    for formatting in list(source.conditional_formatting):
        ranges = range_texts(formatting.sqref)
        pasted = uncovered(pasted_ranges(ranges, bounds, offset), ranges if source is target else [])
        for rule in formatting.rules if pasted else ():
            rule = copy(rule)
            rewrite_rule(rule, translated(ranges, pasted, offset))
            target.conditional_formatting.add(" ".join(pasted), rule)
    for validation in list(source.data_validations.dataValidation):
        ranges = range_texts(validation.sqref)
        pasted = uncovered(pasted_ranges(ranges, bounds, offset), ranges if source is target else [])
        if pasted:
            validation = copy(validation)
            rewrite_validation(validation, translated(ranges, pasted, offset))
            validation.sqref = MultiCellRange(" ".join(pasted))
            target.add_data_validation(validation)


def uncovered(pasted: list[str], covering: list[str]) -> list[str]:
    return [text for text in pasted if not any(CellRange(text).issubset(CellRange(cover)) for cover in covering)]


def pasted_ranges(ranges: list[str], bounds: tuple[int, int, int, int], offset: tuple[int, int]) -> list[str]:
    min_row, min_column, max_row, max_column = bounds
    down, across = offset
    common = ((max(left, min_column), max(top, min_row), min(right, max_column), min(bottom, max_row)) for left, top, right, bottom in map(range_boundaries, ranges))
    return [f"{get_column_letter(left + across)}{top + down}:{get_column_letter(right + across)}{bottom + down}" for left, top, right, bottom in common if left <= right and top <= bottom]


def translated(ranges: list[str], pasted: list[str], offset: tuple[int, int]) -> Callable[[str], str]:
    origin, destination = origin_cell(ranges), origin_cell(pasted)
    return lambda formula: Translator("=" + formula, origin=origin).translate_formula(destination)[1:]
