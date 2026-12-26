from __future__ import annotations

from collections.abc import Callable
import random

from composed_deck_fixture import SCRIPTS_PATH  # noqa: F401

from deck.compose.forms import CHART_LABELS, CHART_SERIES, CUTS, DRAWING_PARTS, FORMS, LAYERS, SHOWS, TABLE_COLUMNS, TABLE_ROWS, TEXT_LIMITS, ItemCount  # noqa: E402
from deck.compose.outline import SPACE_FORMS  # noqa: E402
from deck.deck_look import DeckLook  # noqa: E402
from look.seeds import AT_A_DESK, CONTRASTS, CORNERS, FROM_AFAR, GROUPINGS, IN_A_ROOM, seeds_of  # noqa: E402


LATIN_WORDS = "the river garden opens after rain and nobody waits outside for a second key when volunteers carry benches back inside before evening classes start".split()
KOREAN_WORDS = "마을 도서관은 비가 온 뒤에 문을 열고 저녁 강좌가 시작되기 전까지 자원봉사자가 의자를 다시 안으로 옮겨 놓는다 새 열쇠는 한 사람만 가지고 있다".split()
SHARES = (0.1, 0.5, 1.0)
LONGEST_NAME_SHARE = 0.5
PARTS_WITH_A_TEXT = (0.0, 0.5, 1.0, 1.0)
PAGE_KINDS = (*FORMS, "")
WAYS_TO_READ_IT = (IN_A_ROOM, IN_A_ROOM, AT_A_DESK, FROM_AFAR)
PAPERS = (("#FBFAF7", "#1D2226", "#1F5FA8"), ("#14211C", "#F1F4EE", "#F08A24"), ("#FFFFFF", "#222222", "#0F766E"))
FAMILIES = ("Paperlogy", "Pretendard", "Nanum Myeongjo")


class OutlineWriter:
    def __init__(self, seed: int):
        self.random = random.Random(seed)
        self.words = self.random.choice((LATIN_WORDS, KOREAN_WORDS))

    def said(self, field: str, share: float | None = None) -> str:
        limit = TEXT_LIMITS[field]
        room = share or self.random.choice(SHARES)
        width, text = limit.latin * room, self.random.choice(self.words)
        while not limit.is_exceeded_by(longer := f"{text} {self.random.choice(self.words)}") and len(longer) * (limit.latin / limit.korean if self.words is KOREAN_WORDS else 1) <= width:
            text = longer
        return text

    def many(self, count: ItemCount, make: Callable[[int], object]) -> list:
        return [make(place) for place in range(self.random.randint(count.least, count.most))]

    def distinct(self, count: ItemCount, field: str) -> list[str]:
        share = self.random.choice((0.1, LONGEST_NAME_SHARE))
        return self.many(count, lambda place: f"{place + 1} {self.said(field, share)}")

    def number(self) -> str:
        return f"{self.random.choice((7, 42, 380, 5120, 68400, 1250000)):,}"

    def parts(self, form: str, **others: Callable[[], str]) -> list[dict]:
        texts, named = self.random.choice(PARTS_WITH_A_TEXT), self.random.choice(PARTS_WITH_A_TEXT)
        head, text = self.random.choice(SHARES), self.random.choice(SHARES)
        written = {"text": (texts, lambda: self.said("text", text))} | {name: (named, make) for name, make in others.items()}
        return self.many(FORMS[form].count, lambda place: {"head": f"{place + 1} {self.said('head', head * 0.9)}"} | {name: make() for name, (share, make) in written.items() if self.random.random() < share})

    def table(self) -> dict:
        columns = self.distinct(TABLE_COLUMNS, "cell")
        is_amounts, share = self.random.random() < 0.6, self.random.choice((0.1, 0.5))
        rows = self.many(TABLE_ROWS, lambda place: [f"{place + 1} {self.said('cell', share)}", *(self.number() if is_amounts else self.said("cell", share) for _ in columns[1:])])
        return {"columns": columns, "rows": rows, "mark": rows[-1][0], **({"reading": self.said("reading")} if self.random.random() < 0.7 else {})}

    def chart(self) -> dict:
        labels = self.distinct(CHART_LABELS, "label")
        shows, top = self.random.choice(SHOWS), self.random.choice((9, 100, 48000))
        series = self.many(CHART_SERIES, lambda place: {"name": f"{place + 1} {self.said('label', 0.1)}", "values": [self.random.randint(1, top) for _ in labels]})
        return {"shows": shows, "unit": self.random.choice(("", "%", "£", "명")), "labels": labels, "series": series, "highlight": labels[0], "reading": self.said("reading")}

    def drawing(self) -> dict:
        kind = self.random.choice(("links", "positions", "layers"))
        if kind == "layers":
            return self.layers()
        names = self.distinct(DRAWING_PARTS, "label")
        if kind == "links":
            return {"links": [[first, second] for first, second in zip(names, names[1:])], "accent": names[0], "reading": self.said("reading")}
        return {"positions": [{"label": name, "at": place * 3 + self.random.randint(0, 2)} for place, name in enumerate(names)], "unit": "km", "reading": self.said("reading")}

    def layers(self) -> dict:
        has_text, has_size = self.random.random() < 0.7, self.random.random() < 0.6
        optional = {"text": lambda: self.said("text", 0.6)} if has_text else {}
        optional |= {"size": lambda: self.random.choice((1, 4, 35, 100, 2900))} if has_size else {}
        layers = [{"head": name} | {field: make() for field, make in optional.items()} for name in self.distinct(LAYERS, "label")]
        return {"layers": layers, "cut": self.random.choice(CUTS), "unit": "cm", "accent": layers[-1]["head"], "reading": self.said("reading")}

    def body(self, form: str) -> object:
        makers = {
            "points": lambda: self.parts("points"),
            "asks": lambda: self.parts("asks"),
            "steps": lambda: self.parts("steps", when=lambda: self.said("when")),
            "figures": lambda: self.many(FORMS["figures"].count, lambda place: {"value": self.number() + self.random.choice(("", "%", "명", " kg")), "label": self.said("label"), **({"text": self.said("text")} if self.random.random() < 0.7 else {})}),
            "table": self.table,
            "chart": self.chart,
            "drawing": self.drawing,
        }
        return makers[form]()

    def page(self, form: str) -> dict:
        page = {"title": self.said("title")}
        page |= {name: self.said(name) for name in ("lead", "caveat") if self.random.random() < 0.4}
        page |= {"space": self.said("space")} if form in SPACE_FORMS and self.random.random() < 0.25 else {}
        return page | ({form: self.body(form)} if form else {})

    def outline(self) -> dict:
        forms = self.random.sample(PAGE_KINDS, len(PAGE_KINDS))
        return {"pages": [{"title": self.said("title"), "lead": self.said("lead"), "meta": self.said("meta")}, *map(self.page, forms)]}

    def look(self, shown: str = "") -> DeckLook:
        paper, ink, accent = self.random.choice(PAPERS)
        written = {"subject": "a door, a key, a bench", "paper": paper, "ink": ink, "accent": accent, "display": self.random.choice(FAMILIES), "text": "Pretendard", "density": "regular"}
        written |= {"contrast": self.random.choice(CONTRASTS), "corner": self.random.choice(CORNERS), "grouping": self.random.choice(GROUPINGS), "shown": shown or self.random.choice(WAYS_TO_READ_IT)}
        seeds, issues = seeds_of(written, "look.json")
        assert seeds is not None, issues
        return DeckLook(seeds)
