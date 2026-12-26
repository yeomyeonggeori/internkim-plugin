from __future__ import annotations

from core.text_script import with_plain_spaces


def joined_text(runs: list) -> str:
    return with_plain_spaces("".join(run.text for run in runs))


def replace_in_runs(runs: list, find: str, replace: str) -> int:
    count = 0
    search_start = 0
    while True:
        position = joined_text(runs).find(find, search_start)
        if position < 0:
            return count
        replace_span(runs, position, position + len(find), replace)
        search_start = position + len(replace)
        count += 1


def replace_changed_part(runs: list, text: str) -> None:
    current = joined_text(runs)
    if not current:
        runs[0].text = text
        return
    before = shared_words_length(current, text)
    after = shared_words_length(current[before:][::-1], text[before:][::-1])
    start = before - 1 if before and before == len(current) - after else before
    end = max(len(current) - after, start + 1)
    replace_span(runs, start, end, text[start:len(text) - (len(current) - end)])


def shared_words_length(first: str, second: str) -> int:
    shared = next((index for index, (one, other) in enumerate(zip(first, second)) if one != other), min(len(first), len(second)))
    return next(length for length in range(shared, -1, -1) if is_word_boundary(first, length) and is_word_boundary(second, length))


def is_word_boundary(text: str, index: int) -> bool:
    return index in (0, len(text)) or text[index].isspace() or text[index - 1].isspace()


def replace_span(runs: list, start: int, end: int, replace: str) -> None:
    offset = 0
    replacement_written = False
    for run in runs:
        text = run.text
        run_start, run_end = offset, offset + len(text)
        offset = run_end
        if run_end <= start or run_start >= end:
            continue
        keep_before = text[:max(0, start - run_start)]
        keep_after = text[max(0, end - run_start):] if end < run_end else ""
        run.text = keep_before + ("" if replacement_written else replace) + keep_after
        replacement_written = True
