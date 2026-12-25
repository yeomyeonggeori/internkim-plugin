from __future__ import annotations

import html

from core.office_theme import THEME_SLOTS
from fonts.registry import OFFICE_FAMILY, OFFICE_KOREAN_FAMILY
from look.derive import THEME_COLORS, Look


THEME_NAME = "look"
WORD_THEME_COLORS = {"lt1": "background1", "dk1": "text1", "lt2": "background2", "dk2": "text2", "hlink": "hyperlink", "folHlink": "followedHyperlink"}
SLOT_ORDER = ("dk1", "lt1", "dk2", "lt2", *THEME_SLOTS[4:])
FORMAT_SCHEME = (
    '<a:fmtScheme name="look"><a:fillStyleLst>' + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 + "</a:fillStyleLst><a:lnStyleLst>"
    + '<a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>' * 3 + "</a:lnStyleLst><a:effectStyleLst>"
    + "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3 + "</a:effectStyleLst><a:bgFillStyleLst>"
    + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 + "</a:bgFillStyleLst></a:fmtScheme>"
)


def slot_of(color_name: str) -> str | None:
    return next((slot for slot, name in THEME_COLORS.items() if name == color_name), None)


def word_theme_color(color_name: str) -> str | None:
    slot = slot_of(color_name)
    return WORD_THEME_COLORS.get(slot, slot)


def theme_xml(look: Look, palette: dict[str, str], major: str, minor: str) -> bytes:
    colors = look.theme_colors(palette)
    slots = "".join(f'<a:{slot}><a:srgbClr val="{colors[slot]}"/></a:{slot}>' for slot in SLOT_ORDER)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="{THEME_NAME}"><a:themeElements>'
        f'<a:clrScheme name="{THEME_NAME}">{slots}</a:clrScheme>'
        f'<a:fontScheme name="{THEME_NAME}"><a:majorFont>{typefaces(major)}</a:majorFont><a:minorFont>{typefaces(minor)}</a:minorFont></a:fontScheme>'
        f"{FORMAT_SCHEME}</a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>"
    ).encode("utf-8")


def typefaces(name: str) -> str:
    if name == OFFICE_FAMILY:
        return f'<a:latin typeface="{OFFICE_FAMILY}"/><a:ea typeface=""/><a:cs typeface=""/><a:font script="Hang" typeface="{OFFICE_KOREAN_FAMILY}"/>'
    typeface = html.escape(name, quote=True)
    return f'<a:latin typeface="{typeface}"/><a:ea typeface="{typeface}"/><a:cs typeface="{typeface}"/>'
