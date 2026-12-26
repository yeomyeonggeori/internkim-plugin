from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TypeSetting:
    features_off: tuple[str, ...]

    @property
    def shaping_features(self) -> list[str]:
        return [f"-{feature}" for feature in self.features_off]

    @property
    def css(self) -> str:
        return ", ".join(f'"{feature}" 0' for feature in self.features_off)


LIGATURE_FEATURES = ("liga", "clig")
# ECMA-376 Part 1, 17.3.2.19 kern: a Word run is kerned only from the size it names, and one without it never
UNKERNED = TypeSetting(("kern", *LIGATURE_FEATURES))
# ECMA-376 Part 1, 21.1.2.3.9 rPr kern: a DrawingML run without it is kerned at every size
KERNED = TypeSetting(LIGATURE_FEATURES)
