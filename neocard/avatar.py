from __future__ import annotations

import io
from typing import TYPE_CHECKING

from PIL import Image, ImageEnhance, ImageOps

from .colors import clamp_rgb
from .constants import PORTRAIT_COLORS, PORTRAIT_SATURATION

if TYPE_CHECKING:
    from .models import Theme


def build_portrait(avatar: bytes, theme: Theme, cols: int, rows: int) -> bytes:
    """The avatar cropped to cols x rows, theme-clamped, as lossless WebP"""
    img = ImageEnhance.Color(
        Image.open(io.BytesIO(avatar)).convert("RGB")
    ).enhance(PORTRAIT_SATURATION)
    img = ImageOps.fit(img, (cols, rows))
    data = img.tobytes()
    img.putdata(
        [
            clamp_rgb(data[i : i + 3], theme.px_floor, theme.px_ceil, theme.sat)
            for i in range(0, len(data), 3)
        ]
    )
    snapped = img.quantize(
        colors=PORTRAIT_COLORS,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    buffer = io.BytesIO()
    snapped.save(buffer, "WEBP", lossless=True, quality=100, method=6)
    return buffer.getvalue()
