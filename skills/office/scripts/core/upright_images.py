from __future__ import annotations

import io
from pathlib import Path


# Exif 2.32, 4.6.4: tag 0x0112 tells how a camera was held; 5 to 8 lie on their side
ORIENTATION_TAG = 0x0112
UPRIGHT = 1
QUARTER_TURNS = (5, 6, 7, 8)
KEPT_QUALITY = 92


def orientation(image) -> int:
    return image.getexif().get(ORIENTATION_TAG, UPRIGHT)


def upright_size(image) -> tuple[int, int]:
    width, height = image.size
    return (height, width) if orientation(image) in QUARTER_TURNS else (width, height)


def upright_image_bytes(path: Path) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError

    content = path.read_bytes()
    try:
        with Image.open(io.BytesIO(content)) as image:
            if orientation(image) == UPRIGHT:
                return content
            held = io.BytesIO()
            ImageOps.exif_transpose(image).save(held, image.format, quality=KEPT_QUALITY, icc_profile=image.info.get("icc_profile"))
    except UnidentifiedImageError:
        return content
    return held.getvalue()
