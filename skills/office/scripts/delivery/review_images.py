from __future__ import annotations

import io
from pathlib import Path

from host import script_host
from pdf.place import Place


JPEG_MEDIA_TYPE = "image/jpeg"
MAXIMUM_IMAGE_BYTES = 200_000
MINIMUM_IMAGE_SIDE = 320
JPEG_QUALITY = 85
CLEAR_QUALITY = 90
# TypeSafe rejects a side outside 280 to 1568 pixels and resizes nothing: https://docs.typesafe.ai/images
CLEAR_LONGEST_SIDE, CLEAR_SHORTEST_SIDE = 1560, 280
ENLARGED_AT_MOST = 2.0
OUTLINE_COLOR = (200, 16, 10)
OUTLINE_WIDTH, OUTLINE_MARGIN = 3, 5


def clear_image(image: Path, name: str) -> script_host.Image:
    picture = decoded_rgb(image.read_bytes())
    scale = min(CLEAR_LONGEST_SIDE / max(picture.size), ENLARGED_AT_MOST)
    return script_host.Image(JPEG_MEDIA_TYPE, encoded_jpeg(widened(resized(picture, scale)), CLEAR_QUALITY), name)


def fitted_picture(image: Path, places: list[Place]) -> Path:
    path = image.with_name(f"{image.stem}-shown.jpg")
    path.write_bytes(fitted_jpeg(outlined(decoded_rgb(image.read_bytes()), places)))
    return path


def fitted_jpeg(picture) -> bytes:
    while min(picture.size) >= MINIMUM_IMAGE_SIDE:
        encoded = encoded_jpeg(picture, JPEG_QUALITY)
        if len(encoded) <= MAXIMUM_IMAGE_BYTES:
            return encoded
        picture = resized(picture, 0.8)
    raise ValueError(f"the render does not fit {MAXIMUM_IMAGE_BYTES} bytes above {MINIMUM_IMAGE_SIDE} pixels")


def outlined(picture, places: list[Place]):
    from PIL import ImageDraw

    pen = ImageDraw.Draw(picture)
    for place in places:
        left, top, right, bottom = place.left * picture.width, place.top * picture.height, place.right * picture.width, place.bottom * picture.height
        pen.rectangle((left - OUTLINE_MARGIN, top - OUTLINE_MARGIN, right + OUTLINE_MARGIN, bottom + OUTLINE_MARGIN), outline=OUTLINE_COLOR, width=OUTLINE_WIDTH)
    return picture


def widened(picture):
    from PIL import Image

    if min(picture.size) >= CLEAR_SHORTEST_SIDE:
        return picture
    canvas = Image.new("RGB", tuple(max(side, CLEAR_SHORTEST_SIDE) for side in picture.size), "white")
    canvas.paste(picture, (0, 0))
    return canvas


def ground_lightness(image: Path) -> float:
    grey = decoded_rgb(image.read_bytes()).convert("L")
    return max(range(256), key=grey.histogram().__getitem__) / 255


def decoded_rgb(data: bytes):
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as picture:
            return picture.convert("RGB")
    except (UnidentifiedImageError, OSError) as failure:
        raise ValueError(f"the render is {len(data)} bytes and cannot be read: {failure}") from failure


def encoded_jpeg(picture, quality: int) -> bytes:
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def resized(picture, scale: float):
    from PIL import Image

    return picture.resize(tuple(max(round(side * scale), 1) for side in picture.size), Image.Resampling.LANCZOS)
