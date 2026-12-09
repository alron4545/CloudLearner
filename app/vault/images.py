"""Checks and cleans uploaded photos before they go anywhere near storage.

Every upload is decoded and re-saved by Pillow, which:
  * proves the file really is an image (renaming virus.exe to cat.jpg won't fool it),
  * strips hidden metadata such as GPS location and phone model (EXIF),
  * shrinks huge photos so storage and downloads stay small.
"""

from __future__ import annotations

import hashlib
import io
import time
from dataclasses import dataclass, field

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "GIF", "WEBP"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600
# Refuse "decompression bombs": tiny files that expand into gigantic images.
Image.MAX_IMAGE_PIXELS = 40_000_000

GPS_TAG = 0x8825


class ImageRejected(ValueError):
    """The upload isn't an image we'll accept. The message is safe to show students."""


@dataclass
class CleanImage:
    data: bytes
    content_type: str
    width: int
    height: int
    original_format: str
    original_width: int
    original_height: int
    original_size: int
    removed_metadata: list[str] = field(default_factory=list)
    had_location: bool = False
    sha256: str = ""
    ms: float = 0.0


def clean_image(raw: bytes) -> CleanImage:
    start = time.perf_counter()
    if not raw:
        raise ImageRejected("That file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ImageRejected("That photo is over 8 MB. Try a smaller one.")

    try:
        with Image.open(io.BytesIO(raw)) as probe:
            probe.verify()  # checks the file structure without decoding every pixel
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as err:
        raise ImageRejected("That doesn't look like a real image file.") from err

    if img.format not in ALLOWED_FORMATS:
        raise ImageRejected(f"{img.format} files aren't allowed. Use JPEG, PNG, GIF or WebP.")

    exif = img.getexif()
    removed = sorted({ExifTags.TAGS.get(tag, f"Tag {tag}") for tag in exif})
    had_location = GPS_TAG in exif
    removed += sorted(k for k in img.info if k in {"icc_profile", "xmp", "XML:com.adobe.xmp", "comment", "dpi"})

    original_format, (ow, oh) = img.format, img.size
    img = ImageOps.exif_transpose(img)  # keep the photo the right way up before dropping EXIF
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.getchannel("A"))
        img = background
    else:
        img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85, optimize=True)  # no exif= argument, so no metadata
    data = out.getvalue()

    return CleanImage(
        data=data,
        content_type="image/jpeg",
        width=img.width,
        height=img.height,
        original_format=original_format,
        original_width=ow,
        original_height=oh,
        original_size=len(raw),
        removed_metadata=removed,
        had_location=had_location,
        sha256=hashlib.sha256(data).hexdigest(),
        ms=(time.perf_counter() - start) * 1000,
    )
