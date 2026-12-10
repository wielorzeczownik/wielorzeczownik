from __future__ import annotations

import base64
import io
import re
from functools import lru_cache
from importlib.resources import files
from typing import TYPE_CHECKING

import svgwrite
from fontTools import subset
from fontTools.ttLib import TTFont
from svgwrite.text import TSpan

from .avatar import build_portrait
from .constants import (
    BAR_CELLS,
    CANVAS_WIDTH,
    CARD_RADIUS,
    COLUMN_X,
    FONT_SIZE,
    LINE_HEIGHT,
    PIXEL_COLS,
    PIXEL_SIZE,
    PIXEL_X,
)
from .panel import build_panel

if TYPE_CHECKING:
    from svgwrite.drawing import Drawing

    from .models import Profile, Settings, Theme

PORTRAIT_TOP = 16
PORTRAIT_BOTTOM_GAP = LINE_HEIGHT + 12  # clearance above the terminal line
FOOTER_GAP = 2 * LINE_HEIGHT
BOTTOM_MARGIN = 20
FOOTER_X = 15
CELL_WIDTH = FONT_SIZE * 0.6  # JetBrains Mono advance is 600/1000 em
# Windows' default caret blink: 530 ms on, 530 ms off
CURSOR_BLINK = "1.06s"
# the footer rule ends where the info column's bar ends
RULE_CELLS = round((COLUMN_X - FOOTER_X) / CELL_WIDTH) + BAR_CELLS

LORE_PID = """<!--
     $ ps -p 0
       PID  PPID  START   CMD
         0     0  1945    [eniac]
     no parent. it started before init.
     PID 0 - do not kill.
-->"""
FONT_FAMILY = "JetBrainsMono"
FONT_STACK = f"'{FONT_FAMILY}', ui-monospace, SFMono-Regular, monospace"
FONT_FILE = "JetBrainsMonoNF.woff2"
BASE_CHARS = "".join(chr(c) for c in range(0x20, 0x7F)) + "─█●—∞·"


@lru_cache(maxsize=1)
def _source_font() -> bytes:
    return (files("neocard") / "assets" / FONT_FILE).read_bytes()


@lru_cache(maxsize=8)
def _font_face(charset: str) -> str:
    """Embed JetBrains Mono Nerd Font, subset to charset, as a base64 face"""
    # a fresh timestamp would make every daily card differ byte-for-byte
    font = TTFont(io.BytesIO(_source_font()), recalcTimestamp=False)
    options = subset.Options(
        desubroutinize=True,
        hinting=False,
        layout_features=[],
        # OFL 1.1 wants the notice to travel with every copy, and each
        # card embeds one: keep copyright (0), license (13), URL (14)
        name_IDs=[0, 13, 14],
        glyph_names=False,
        legacy_kern=False,
        notdef_outline=False,
    )
    options.flavor = "woff2"
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=[ord(c) for c in charset])
    subsetter.subset(font)
    buffer = io.BytesIO()
    font.save(buffer)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return (
        f"@font-face{{font-family:'{FONT_FAMILY}';font-display:swap;"
        f"src:url(data:font/woff2;base64,{encoded}) format('woff2');}}"
    )


def _charset(*elements: object) -> str:
    """Unique sorted characters used across the given SVG text elements"""
    text = "".join(
        re.sub(r"<[^>]+>", "", el.tostring())  # type: ignore[attr-defined]
        for el in elements
    )
    return "".join(sorted(set(BASE_CHARS) | set(text)))


def _stylesheet(theme: Theme, charset: str) -> str:
    return (
        f"{_font_face(charset)}"
        f".key{{fill:{theme.key};}}.value{{fill:{theme.value};}}"
        f".cc{{fill:{theme.cc};}}text,tspan{{white-space:pre;}}"
        # the portrait is upscaled 7x and must not be smoothed
        "image{image-rendering:pixelated;image-rendering:crisp-edges;}"
        f".cursor{{animation:blink {CURSOR_BLINK} steps(1,end) infinite;}}"
        "@keyframes blink{50%{fill-opacity:0;}}"
        "@media (prefers-reduced-motion:reduce){.cursor{animation:none;}}"
    )


def _portrait(
    dwg: Drawing, profile: Profile, theme: Theme, top: int, rows: int
) -> object:
    """Embed the pixel-art avatar as a single upscaled image"""
    webp = build_portrait(profile.avatar, theme, PIXEL_COLS, rows)
    encoded = base64.b64encode(webp).decode("ascii")
    return dwg.image(
        f"data:image/webp;base64,{encoded}",
        insert=(PIXEL_X, top),
        size=(PIXEL_COLS * PIXEL_SIZE, rows * PIXEL_SIZE),
    )


def _footer(
    dwg: Drawing, profile: Profile, theme: Theme, footer_y: int
) -> list[object]:
    """A full-width terminal prompt line with a blinking cursor"""
    rule = dwg.text(
        "─" * RULE_CELLS,
        insert=(FOOTER_X, footer_y - LINE_HEIGHT),
        fill=theme.cc,
    )
    prompt = dwg.text("", insert=(FOOTER_X, footer_y), fill=theme.fg)
    for child in (
        TSpan("visitor@", class_="cc"),
        TSpan(profile.user, class_="key"),
        TSpan(":", class_="cc"),
        TSpan("~", class_="value"),
        TSpan("$ ", class_="cc"),
        TSpan("█", class_="key cursor"),
    ):
        prompt.add(child)
    return [rule, prompt]


def render(profile: Profile, theme: Theme, settings: Settings) -> str:
    """Render one themed card to an SVG string"""
    panel, last_y = build_panel(profile, theme, settings)
    footer_y = last_y + FOOTER_GAP
    height = footer_y + BOTTOM_MARGIN

    portrait_bottom = footer_y - PORTRAIT_BOTTOM_GAP
    rows = (portrait_bottom - PORTRAIT_TOP) // PIXEL_SIZE

    dwg = svgwrite.Drawing(size=(f"{CANVAS_WIDTH}px", f"{height}px"))
    dwg["font-family"] = FONT_STACK
    dwg["font-size"] = f"{FONT_SIZE}px"
    footer = _footer(dwg, profile, theme, footer_y)
    dwg.defs.add(dwg.style(_stylesheet(theme, _charset(panel, *footer))))
    dwg.add(
        dwg.rect(
            (0, 0),
            (f"{CANVAS_WIDTH}px", f"{height}px"),
            fill=theme.bg,
            rx=CARD_RADIUS,
        )
    )
    dwg.add(_portrait(dwg, profile, theme, PORTRAIT_TOP, rows))
    dwg.add(panel)
    for element in footer:
        dwg.add(element)
    document: str = dwg.tostring()
    # Tuck the hidden lore
    return document.replace("</svg>", f"{LORE_PID}</svg>", 1)
