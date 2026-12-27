from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top

    def gap_to(self, other: "Place") -> float:
        return max(self.left - other.right, other.left - self.right, self.top - other.bottom, other.top - self.bottom, 0.0)

    def shared_area(self, other: "Place") -> float:
        width = min(self.right, other.right) - max(self.left, other.left)
        height = min(self.bottom, other.bottom) - max(self.top, other.top)
        return max(width, 0.0) * max(height, 0.0)
