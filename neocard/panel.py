from __future__ import annotations

from typing import TYPE_CHECKING

from svgwrite.text import Text, TSpan

from .colors import language_color
from .constants import (
    BAR_CELLS,
    COLUMN_X,
    LEADER,
    LEGEND_LANGS,
    LINE_HEIGHT,
    SOCIAL_FALLBACK_ICON,
    SOCIAL_ICONS,
    SOCIALS_PER_ROW,
    TEXT_TOP,
)
from .languages import OTHER, Segment, split_languages, usage_segments
from .time_utils import account_age

if TYPE_CHECKING:
    from collections.abc import Callable

    from .models import Profile, Settings, Theme

# API identity rows: name -> (label, value getter).
_IDENTITY: dict[str, tuple[str, Callable[[Profile], object]]] = {
    "uptime": ("Uptime", lambda p: account_age(p.created_at)),
    "host": ("Host", lambda p: p.company),
    "kernel": ("Kernel", lambda p: p.bio),
    "website": (
        "Website",
        lambda p: (
            p.blog.replace("https://", "").replace("http://", "")
            if p.blog
            else None
        ),
    ),
}

# Stat rows
_STATS: dict[str, tuple[str, Callable[[Profile], int]]] = {
    "repos": ("Repos", lambda p: p.public_repos),
    "stars": ("Stars", lambda p: p.stars),
    "followers": ("Followers", lambda p: p.followers),
    "following": ("Following", lambda p: p.following),
    "commits": ("Commits", lambda p: p.commits),
    "prs": ("PRs", lambda p: p.prs),
    "issues": ("Issues", lambda p: p.issues),
}
STATS_PER_ROW = 4
# Closes every heading rule
RULE_TAIL = "-—-"

Children = list[TSpan]


def _cc(text: str) -> TSpan:
    return TSpan(text, class_="cc")


def _key(text: str) -> TSpan:
    return TSpan(text, class_="key")


def _val(text: str) -> TSpan:
    return TSpan(text, class_="value")


def _colored(text: str, color: str) -> TSpan:
    return TSpan(text, fill=color)


def _icon(name: str, icons: dict[str, str]) -> Children:
    """Leading Nerd Font icon (glyph + trailing space) for a field, if any"""
    glyph = icons.get(name, "")
    return [TSpan(f"{glyph} ", class_="key")] if glyph else []


def _icon_pad(name: str, icons: dict[str, str]) -> int:
    return 2 if icons.get(name) else 0  # glyph + space


def _dotted_key(key: str) -> Children:
    """Render Languages.Programming as colored keys joined by muted dots"""
    spans: Children = []
    for i, part in enumerate(key.split(".")):
        if i:
            spans.append(_cc("."))
        spans.append(_key(part))
    return spans


def _kv(key: str, value: Children, icons: dict[str, str]) -> Children:
    # LEADER also counts the colon and the spaces either side of the dots
    count = max(LEADER - len(":  ") - _icon_pad(key, icons) - len(key), 1)
    leader = _cc(f" {'.' * count} ")
    return [*_icon(key, icons), *_dotted_key(key), TSpan(":"), leader, *value]


def _rule(title: str) -> Children:
    """A heading whose rule ends where the usage bar ends"""
    fill = BAR_CELLS - len(title) - len(" ") - len(RULE_TAIL)
    dashes = "—" * max(fill, 0) + RULE_TAIL
    return [TSpan(title), _cc(f" {dashes}")]


def _language_value(names: list[str], theme: Theme) -> Children:
    spans: Children = []
    for i, name in enumerate(names):
        if i:
            spans.append(_cc(", "))
        spans.append(_colored(name, language_color(name, theme)))
    return spans


def _legend(segments: list[Segment], theme: Theme) -> Children:
    """Name the leading languages; everything unnamed collapses into Other"""
    langs = [s for s in segments if s.name != OTHER][:LEGEND_LANGS]
    rest = 100 - sum(seg.percent for seg in langs)
    entries = [*langs, Segment(OTHER, 0, rest)] if rest > 0 else langs
    spans: Children = []
    for i, seg in enumerate(entries):
        if i:
            spans.append(_cc("  "))
        spans.append(_colored("●", language_color(seg.name, theme)))
        spans.append(_cc(f" {seg.name} {seg.percent}%"))
    return spans


def _stats(pairs: list[tuple[str, int]], icons: dict[str, str]) -> Children:
    spans: Children = []
    for i, (label, value) in enumerate(pairs):
        if i:
            spans.append(_cc(" | "))
        spans += [*_icon(label, icons), _key(label), _val(f" {value:,}")]
    return spans


def _handle(url: str) -> str:
    """The account name a social URL ends in, without scheme or host"""
    path = url.split("://", 1)[-1].strip("/")
    _, _, tail = path.partition("/")
    return tail.rsplit("/", 1)[-1] or path


def _social_bar(
    pairs: tuple[tuple[str, str], ...], icons: dict[str, str]
) -> Children:
    """One row of the socials bar, laid out like the GitHub Stats rows"""
    spans: Children = []
    for i, (provider, url) in enumerate(pairs):
        if i:
            spans.append(_cc(" | "))
        glyph = icons.get(provider) or SOCIAL_ICONS.get(
            provider, SOCIAL_FALLBACK_ICON
        )
        spans += [_key(f"{glyph} "), _val(_handle(url))]
    return spans


def _merge_socials(
    api: tuple[tuple[str, str], ...], manual: tuple[tuple[str, str], ...]
) -> tuple[tuple[str, str], ...]:
    """CLI links extend the API's; a URL listed twice keeps its first slot"""
    seen: set[str] = set()
    merged: list[tuple[str, str]] = []
    for provider, url in (*api, *manual):
        if url not in seen:
            seen.add(url)
            merged.append((provider, url))
    return tuple(merged)


def _socials(profile: Profile, settings: Settings) -> list[Children]:
    pairs = _merge_socials(profile.socials, settings.socials)
    return [
        _social_bar(pairs[start : start + SOCIALS_PER_ROW], settings.icons)
        for start in range(0, len(pairs), SOCIALS_PER_ROW)
    ]


def _identity(profile: Profile, settings: Settings) -> list[Children]:
    lines: list[Children] = []
    for name in settings.fields:
        if name == "socials":  # a bar, not a key/value row
            lines += _socials(profile, settings)
            continue
        entry = _IDENTITY.get(name)
        if entry is None:
            continue
        label, getter = entry
        value = getter(profile)
        if value:
            lines.append(_kv(label, [_val(str(value))], settings.icons))
    return lines


def _language_section(
    profile: Profile, theme: Theme, settings: Settings
) -> list[Children]:
    programming, markup = split_languages(
        profile.lang_bytes,
        settings.programming_limit,
        settings.markup_limit,
        settings.language_sort,
    )
    rows: list[Children] = []
    if programming:
        rows.append(
            _kv(
                "Programming",
                _language_value(programming, theme),
                settings.icons,
            )
        )
    if markup:
        rows.append(
            _kv("Markup", _language_value(markup, theme), settings.icons)
        )
    rows += [
        _kv(key, [_val(settings.manual[key])], settings.icons)
        for key in ("Frameworks", "Real")
        if settings.manual.get(key)
    ]
    segments = usage_segments(
        profile.lang_bytes, BAR_CELLS, settings.bar_top, settings.language_sort
    )
    if segments:
        rows.append(
            [
                _colored("█" * seg.cells, language_color(seg.name, theme))
                for seg in segments
                if seg.cells
            ]
        )
        rows.append(_legend(segments, theme))
    if not rows:
        return []
    return [_rule("Languages"), *rows]


def _hobbies(settings: Settings) -> list[Children]:
    rows = [
        _kv(key, [_val(settings.manual[key])], settings.icons)
        for key in ("Software", "Hardware")
        if settings.manual.get(key)
    ]
    if not rows:
        return []
    return [_rule("Hobbies"), *rows]


def _system(settings: Settings) -> list[Children]:
    if not settings.jokes:
        return []
    return [
        _rule("System"),
        *(
            _kv(label, [_val(value)], settings.icons)
            for label, value in settings.jokes.items()
        ),
    ]


def _stats_section(profile: Profile, settings: Settings) -> list[Children]:
    pairs = [
        (_STATS[name][0], _STATS[name][1](profile))
        for name in settings.stats
        if name in _STATS
    ]
    if not pairs:
        return []
    return [
        _rule("GitHub Stats"),
        *(
            _stats(pairs[start : start + STATS_PER_ROW], settings.icons)
            for start in range(0, len(pairs), STATS_PER_ROW)
        ),
    ]


def _blocks(theme: Theme) -> list[Children]:
    return [[_colored("███", color) for color in row] for row in theme.blocks]


_SECTIONS: dict[str, Callable[[Profile, Theme, Settings], list[Children]]] = {
    "identity": lambda p, _t, s: _identity(p, s),
    "system": lambda _p, _t, s: _system(s),
    "languages": _language_section,
    "hobbies": lambda _p, _t, s: _hobbies(s),
    "stats": lambda p, _t, s: _stats_section(p, s),
}


def build_panel(
    profile: Profile, theme: Theme, settings: Settings
) -> tuple[Text, int]:
    """Build the right-hand info column"""
    lines: list[Children] = [_rule(f"{profile.user}@github")]
    for name in settings.sections:
        build = _SECTIONS.get(name)
        section = build(profile, theme, settings) if build else []
        if section:
            lines.append([])  # blank spacer before each populated section
            lines += section
    lines.append([])
    lines += _blocks(theme)

    text = Text("", insert=(COLUMN_X, TEXT_TOP), fill=theme.fg)
    y = TEXT_TOP
    for children in lines:
        row = TSpan("", x=[COLUMN_X], y=[y])
        for child in children:
            row.add(child)
        text.add(row)
        y += LINE_HEIGHT
    return text, y - LINE_HEIGHT
