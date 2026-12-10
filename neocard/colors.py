from __future__ import annotations

import colorsys
import math
from typing import TYPE_CHECKING

from .constants import LANG_COLORS, LANG_FALLBACK

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .models import Theme

RGB = tuple[int, int, int]
CHANNEL_MAX = 255  # 8-bit color channel

# Text must reach WCAG AA (4.5:1) against the card background
MIN_CONTRAST = 4.5
# How finely lightness is walked toward white/black to reach MIN_CONTRAST
READABLE_STEPS = 20
# Backgrounds darker than this get lighter text, brighter ones darker text
DARK_BG_LUMINANCE = 0.5

# sRGB -> relative luminance, straight from WCAG 2.x
SRGB_LINEAR_KNEE = 0.03928  # below this the curve is linear
SRGB_LINEAR_SLOPE = 12.92
SRGB_OFFSET = 0.055
SRGB_GAMMA = 2.4
LUMA_WEIGHTS = (0.2126, 0.7152, 0.0722)  # eye sensitivity to R, G, B
CONTRAST_FLARE = 0.05  # ambient light added to both sides of the ratio


def hex_to_rgb(value: str) -> RGB:
    red, green, blue = bytes.fromhex(value.lstrip("#"))
    return red, green, blue


def rgb_to_hex(rgb: RGB) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _to_rgb(r: float, g: float, b: float) -> RGB:
    return (
        round(r * CHANNEL_MAX),
        round(g * CHANNEL_MAX),
        round(b * CHANNEL_MAX),
    )


def clamp_rgb(rgb: Sequence[int], floor: float, ceil: float, sat: float) -> RGB:
    """Keep hue but clamp HSV value into [floor, ceil] and scale saturation"""
    h, s, v = colorsys.rgb_to_hsv(*(c / CHANNEL_MAX for c in rgb))
    return _to_rgb(
        *colorsys.hsv_to_rgb(h, min(s * sat, 1.0), max(min(v, ceil), floor))
    )


def clamp_lightness(
    hex_color: str, floor: float, ceil: float, sat: float
) -> str:
    return rgb_to_hex(clamp_rgb(hex_to_rgb(hex_color), floor, ceil, sat))


def _luminance(hex_color: str) -> float:
    def linear(c: int) -> float:
        c_ = c / CHANNEL_MAX
        if c_ <= SRGB_LINEAR_KNEE:
            return c_ / SRGB_LINEAR_SLOPE
        return math.pow((c_ + SRGB_OFFSET) / (1 + SRGB_OFFSET), SRGB_GAMMA)

    r, g, b = (linear(c) for c in hex_to_rgb(hex_color))
    w_r, w_g, w_b = LUMA_WEIGHTS
    return w_r * r + w_g * g + w_b * b


def contrast(a: str, b: str) -> float:
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + CONTRAST_FLARE) / (low + CONTRAST_FLARE)


def _readable(hex_color: str, bg: str) -> str:
    """Walk HLS lightness away from the background until the text reads"""
    rgb = hex_to_rgb(hex_color)
    h, light, s = colorsys.rgb_to_hls(*(c / CHANNEL_MAX for c in rgb))
    target = 1.0 if _luminance(bg) < DARK_BG_LUMINANCE else 0.0
    color = hex_color
    for step in range(READABLE_STEPS + 1):
        mixed = light + (target - light) * step / READABLE_STEPS
        color = rgb_to_hex(_to_rgb(*colorsys.hls_to_rgb(h, mixed, s)))
        if contrast(color, bg) >= MIN_CONTRAST:
            break
    return color


def language_color(name: str, theme: Theme) -> str:
    """Brand color for a language, pushed until it reads on the background"""
    base = LANG_COLORS.get(name, LANG_FALLBACK)
    clamped = clamp_lightness(base, theme.v_floor, theme.v_ceil, theme.sat)
    return _readable(clamped, theme.bg)
