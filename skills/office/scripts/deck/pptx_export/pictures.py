from __future__ import annotations

from dataclasses import dataclass
import html
import io
from pathlib import Path

from core.image_formats import OFFICE_PICTURE_TYPES
from deck.pptx_export.shapes import box_xml, place_xml, preset_geometry_xml
from deck.pptx_export.text import SlideScale, paragraph_width_needed


PICTURE = "picture"
IMAGE_RELATIONSHIP_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
FORMATS_EVERY_VIEWER_DRAWS = ("PNG", "JPEG")
CROP_SCALE = 100000
PLATED_PARTS_START = 10000
KEPT_CLEAR = 16


@dataclass(frozen=True)
class PicturePart:
    relationship_id: str
    file_name: str
    content: bytes
    size: tuple[int, int]


@dataclass(frozen=True)
class Crop:
    left: float = 0
    top: float = 0
    right: float = 0
    bottom: float = 0

    @property
    def xml(self) -> str:
        sides = {"l": self.left, "t": self.top, "r": self.right, "b": self.bottom}
        cut = "".join(f' {side}="{round(share * CROP_SCALE)}"' for side, share in sides.items() if share > 0)
        return f"<a:srcRect{cut}/>" if cut else ""


def covering_crop(size: tuple[int, int], box: dict, focus: list[float]) -> Crop:
    width, height = box["right"] - box["left"], box["bottom"] - box["top"]
    scale = max(width / size[0], height / size[1])
    across, down = 1 - width / (size[0] * scale), 1 - height / (size[1] * scale)
    return Crop(across * focus[0], down * focus[1], across * (1 - focus[0]), down * (1 - focus[1]))


def contained_box(size: tuple[int, int], box: dict, focus: list[float]) -> dict:
    width, height = box["right"] - box["left"], box["bottom"] - box["top"]
    scale = min(width / size[0], height / size[1])
    left, top = box["left"] + (width - size[0] * scale) * focus[0], box["top"] + (height - size[1] * scale) * focus[1]
    return {"left": left, "top": top, "right": left + size[0] * scale, "bottom": top + size[1] * scale}


def picture_part(path: Path, relationship_id: str) -> PicturePart:
    from PIL import Image

    content = path.read_bytes()
    with Image.open(io.BytesIO(content)) as image:
        size, image_format = image.size, image.format
        if image_format not in FORMATS_EVERY_VIEWER_DRAWS:
            image_format, content = "PNG", png_bytes(image)
    return PicturePart(relationship_id, f"{path.name.replace('.', '')}.{OFFICE_PICTURE_TYPES[image_format].partition('/')[2]}", content, size)


def png_bytes(image) -> bytes:
    held = io.BytesIO()
    image.save(held, "PNG")
    return held.getvalue()


def clear_of_pictures(block: dict, shapes: list[dict]) -> dict:
    boxes = [(shape["plate"] or shape)["box"] for shape in shapes if shape["geometry"] == PICTURE]
    beside = [box["left"] - KEPT_CLEAR for box in boxes if meets(box, block["box"]) and box["left"] - KEPT_CLEAR >= text_right(block)]
    return block | {"box": block["box"] | {"right": min(beside)}} if beside else block


def meets(first: dict, second: dict) -> bool:
    return first["left"] < second["right"] and second["left"] < first["right"] and first["top"] < second["bottom"] and second["top"] < first["bottom"]


def text_right(block: dict) -> float:
    if any(paragraph["alignment"] != "l" for paragraph in block["paragraphs"]):
        return block["box"]["right"]
    return block["box"]["left"] + block["insets"]["left"] + max(map(paragraph_width_needed, block["paragraphs"])) + block["insets"]["right"]


def slide_picture_parts(shapes: list[dict], layers_path: Path, first_relationship_number: int) -> dict[str, PicturePart]:
    sources = dict.fromkeys(shape["source"] for shape in shapes if shape["geometry"] == PICTURE)
    return {source: picture_part(layers_path / source, f"rId{number}") for number, source in enumerate(sources, start=first_relationship_number)}


def picture_relationships_xml(parts: dict[str, PicturePart]) -> str:
    return "".join(f'<Relationship Id="{part.relationship_id}" Type="{IMAGE_RELATIONSHIP_TYPE}" Target="../media/{part.file_name}"/>' for part in parts.values())


def picture_shape_xml(shape_id: int, shape: dict, part: PicturePart, scale: SlideScale) -> str:
    if not shape["plate"]:
        return picture_xml(shape_id, shape, part, scale)
    first_part_id = PLATED_PARTS_START + 2 * shape_id
    plate = box_xml(first_part_id, shape["plate"], scale)
    return grouped_xml(shape_id, shape, scale, plate + picture_xml(first_part_id + 1, shape, part, scale))


def picture_xml(shape_id: int, shape: dict, part: PicturePart, scale: SlideScale) -> str:
    box = contained_box(part.size, shape["box"], shape["focus"]) if shape["fit"] == "contain" else shape["box"]
    crop = covering_crop(part.size, box, shape["focus"]) if shape["fit"] == "cover" else Crop()
    return (
        f'<p:pic><p:nvPicPr>{named_xml(shape_id, shape)}<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        f'<p:blipFill><a:blip r:embed="{part.relationship_id}"/>{crop.xml}<a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm>{place_xml(box, scale)}</a:xfrm>{preset_geometry_xml(shape["outline"], box)}</p:spPr></p:pic>'
    )


def grouped_xml(shape_id: int, shape: dict, scale: SlideScale, parts_xml: str) -> str:
    place = place_xml(shape["plate"]["box"], scale)
    held = place.replace("<a:off ", "<a:chOff ").replace("<a:ext ", "<a:chExt ")
    return f"<p:grpSp><p:nvGrpSpPr>{named_xml(shape_id, shape)}<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>{place}{held}</a:xfrm></p:grpSpPr>{parts_xml}</p:grpSp>"


def named_xml(shape_id: int, shape: dict) -> str:
    return f'<p:cNvPr id="{shape_id}" name="{html.escape(shape["name"])}" descr="{html.escape(shape["description"])}"/>'

