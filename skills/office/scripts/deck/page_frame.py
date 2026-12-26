from __future__ import annotations

from dataclasses import dataclass, replace


PAGE_HEIGHT = 900
BESIDE_A_PICTURE = 64


@dataclass(frozen=True)
class PixelBox:
    left: float
    top: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height


@dataclass(frozen=True)
class PageFrame:
    width: int = 1600
    left: float = 96
    right: float = 1504
    top: float = 72
    foot_line: float = 800
    photo: PixelBox = PixelBox(960, 0, 640, PAGE_HEIGHT)
    space: PixelBox = PixelBox(1144, 270, 360, 360)

    @property
    def size(self) -> tuple[int, int]:
        return self.width, PAGE_HEIGHT

    @property
    def declarations(self) -> dict[str, str]:
        edges = {"width": self.width, "left": self.left, "right": self.width - self.right, "top": self.top, "below": PAGE_HEIGHT - self.foot_line}
        beside = {"beside-photo": self.width - self.photo.left + BESIDE_A_PICTURE, "beside-space": self.width - self.space.left + BESIDE_A_PICTURE}
        placed = {f"{name}-{side}": getattr(box, side) for name, box in (("photo", self.photo), ("space", self.space)) for side in ("left", "top", "width", "height")}
        return {name: f"{value:g}px" for name, value in ({f"page-{side}": value for side, value in edges.items()} | beside | placed).items()}


OWN_FRAME = PageFrame()
FRAME_WITHOUT_A_FOOT = replace(OWN_FRAME, foot_line=PAGE_HEIGHT - OWN_FRAME.top)
