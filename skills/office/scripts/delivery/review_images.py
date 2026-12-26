from __future__ import annotations

import io

from host import script_host


IMAGE_MEDIA_TYPE = "image/png"
JPEG_MEDIA_TYPE = "image/jpeg"
MAXIMUM_IMAGE_BYTES = 200_000
MINIMUM_IMAGE_SIDE = 320
JPEG_QUALITY = 85


def fit_image(data: bytes) -> script_host.Image:
    if len(data) <= MAXIMUM_IMAGE_BYTES:
        return script_host.Image(IMAGE_MEDIA_TYPE, data)
    picture = decoded_rgb(data)
    while picture.width >= MINIMUM_IMAGE_SIDE and picture.height >= MINIMUM_IMAGE_SIDE:
        encoded = encoded_jpeg(picture)
        if len(encoded) <= MAXIMUM_IMAGE_BYTES:
            return script_host.Image(JPEG_MEDIA_TYPE, encoded)
        picture = resized(picture, picture.width * 4 // 5, picture.height * 4 // 5)
    raise ValueError(f"the render does not fit {MAXIMUM_IMAGE_BYTES} bytes above {MINIMUM_IMAGE_SIDE} pixels")


def decoded_rgb(data: bytes):
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as picture:
            return picture.convert("RGB")
    except (UnidentifiedImageError, OSError) as failure:
        raise ValueError(f"the render is {len(data)} bytes and cannot be shrunk: {failure}") from failure


def encoded_jpeg(picture) -> bytes:
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()


def resized(picture, width: int, height: int):
    from PIL import Image

    return picture.resize((max(width, 1), max(height, 1)), Image.Resampling.BOX)
