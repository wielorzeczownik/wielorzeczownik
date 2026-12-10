from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .config import (
    DEFAULT_BAR_TOP,
    DEFAULT_FIELDS,
    DEFAULT_LANGUAGE_SORT,
    DEFAULT_MARKUP_LIMIT,
    DEFAULT_PROGRAMMING_LIMIT,
    DEFAULT_SECTIONS,
    DEFAULT_STATS,
    DEFAULT_USER,
)
from .constants import ICONS, THEMES
from .github import GitHubClient
from .models import Settings
from .svg import render


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate neofetch profile cards"
    )
    parser.add_argument(
        "-u",
        "--user",
        help="GitHub username (default: $GITHUB_REPOSITORY_OWNER, "
        f"else {DEFAULT_USER})",
    )
    parser.add_argument(
        "-t",
        "--token",
        help="GitHub token (default: $GH_TOKEN, else $GITHUB_TOKEN, "
        "else anonymous)",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path(),
        help="Directory to write neofetch-<theme>.svg into "
        "(default: current directory)",
    )

    content = parser.add_argument_group("content (API rows have no override)")
    content.add_argument("--frameworks", help="Frameworks row")
    content.add_argument("--real", help="Real (spoken) row")
    content.add_argument("--hobbies-software", help="Software row")
    content.add_argument("--hobbies-hardware", help="Hardware row")
    content.add_argument(
        "--system",
        action="append",
        metavar="LABEL=VALUE",
        help="System section line, repeatable",
    )
    content.add_argument(
        "--social",
        action="append",
        metavar="PROVIDER=URL",
        help="Extra socials bar entry, repeatable. GitHub only knows a few "
        "platforms, e.g. --social 'discord=https://discord.gg/xyz'",
    )
    content.add_argument(
        "--icon",
        action="append",
        metavar="LABEL=GLYPH",
        help="Set a field's Nerd Font icon, repeatable. Takes a literal "
        "glyph or a codepoint, e.g. --icon 'GPU=U+F108'",
    )

    layout = parser.add_argument_group("layout / selection")
    layout.add_argument(
        "--sections",
        metavar="A,B,...",
        help="Section order (identity,system,languages,hobbies,stats)",
    )
    layout.add_argument(
        "--fields",
        metavar="A,B,...",
        help="API rows to show, in order (uptime,host,kernel,website,socials)",
    )
    layout.add_argument(
        "--stats",
        metavar="A,B,...",
        help="Stats to show, in order "
        "(repos,stars,followers,following,commits,prs,issues)",
    )
    layout.add_argument(
        "--language-sort",
        choices=("size", "name"),
        default=DEFAULT_LANGUAGE_SORT,
        help="Language ordering (default: %(default)s)",
    )
    layout.add_argument(
        "--programming-limit",
        type=int,
        default=DEFAULT_PROGRAMMING_LIMIT,
        help="Programming languages listed (default: %(default)s)",
    )
    layout.add_argument(
        "--markup-limit",
        type=int,
        default=DEFAULT_MARKUP_LIMIT,
        help="Markup languages listed (default: %(default)s)",
    )
    layout.add_argument(
        "--bar-top",
        type=int,
        default=DEFAULT_BAR_TOP,
        help="Languages in the usage bar, 0 hides it (default: %(default)s)",
    )
    return parser


def _csv(text: str | None, fallback: list[str]) -> list[str]:
    if text is None:
        return list(fallback)
    return [item.strip().lower() for item in text.split(",") if item.strip()]


def _manual(args: argparse.Namespace) -> dict[str, str]:
    rows = {
        "Frameworks": args.frameworks,
        "Real": args.real,
        "Software": args.hobbies_software,
        "Hardware": args.hobbies_hardware,
    }
    return {key: value for key, value in rows.items() if value}


def _glyph(text: str) -> str:
    """Accept a literal glyph or a 'U+XXXX' codepoint (readable in YAML)"""
    text = text.strip()
    if text[:2].upper() == "U+":
        codepoint = text[2:]
        return chr(int(codepoint, 16))
    return text


def _pairs(items: list[str] | None) -> list[tuple[str, str]]:
    """Stripped LABEL=VALUE pairs in the order given; lines without = drop"""
    pairs = []
    for item in items or []:
        label, sep, value = item.partition("=")
        if sep:
            pairs.append((label.strip(), value.strip()))
    return pairs


def _icons(args: argparse.Namespace) -> dict[str, str]:
    return ICONS | {label: _glyph(glyph) for label, glyph in _pairs(args.icon)}


def _social_links(args: argparse.Namespace) -> tuple[tuple[str, str], ...]:
    """Provider/URL pairs, ordered as given, appended to the API's own"""
    return tuple(
        (provider.lower(), url) for provider, url in _pairs(args.social) if url
    )


def _jokes(args: argparse.Namespace) -> dict[str, str]:
    return dict(_pairs(args.system))


def _run(argv: list[str] | None) -> int:
    args = build_parser().parse_args(argv)
    user = (
        args.user or os.environ.get("GITHUB_REPOSITORY_OWNER") or DEFAULT_USER
    )
    settings = Settings(
        manual=_manual(args),
        jokes=_jokes(args),
        socials=_social_links(args),
        icons=_icons(args),
        sections=_csv(args.sections, DEFAULT_SECTIONS),
        fields=_csv(args.fields, DEFAULT_FIELDS),
        stats=_csv(args.stats, DEFAULT_STATS),
        language_sort=args.language_sort,
        programming_limit=args.programming_limit,
        markup_limit=args.markup_limit,
        bar_top=args.bar_top,
    )
    profile = GitHubClient(user, args.token).fetch_profile()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        path = args.output_dir / f"neofetch-{theme.name}.svg"
        path.write_text(render(profile, theme, settings), encoding="utf-8")
        print(f"wrote {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point for both ``python -m neocard`` and the ``neocard`` script"""
    try:
        return _run(argv)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except (OSError, ValueError) as error:  # network, disk, bad --icon glyph
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
