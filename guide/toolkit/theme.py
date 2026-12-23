#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml", "fonttools[woff]==4.67.0"]
# ///
"""The project theme of a guide: the colors, fonts, and PDF values in theme/theme.yaml.

A guide has a project theme when theme/theme.yaml exists (specs/010-theme-packs,
contracts/theme-file.md). The options it may set are declared by the guide's adapter in
the `theme` block of adapter.yaml, together with the mapping from a theme pack's design
intent. This module loads and validates a theme and turns it into CSS and PDF settings;
branding.py (Antora), mkdocs_macros.py (MkDocs), and pandoc/render.sh (gfm) apply it. A
build reads the project theme only: no network, no model, the same output every time.

Theme files are untrusted data. Only stylesheets, fonts, license texts, data files, and
images are allowed, no symbolic links, and neither a stylesheet nor an SVG file may
refer to anything outside theme/ or carry code. The CSS scan is a tokenizer after CSS
Syntax Level 3 and fails closed: what it cannot read is a problem.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

Pairs = list[tuple[str, str]]           # (location, message), as in branding.py

THEME_DIR = "theme"
THEME_FILE = "theme/theme.yaml"
GENERATED_CSS = "guide-theme.css"

SCHEMA = 1
SCHEMES = ("light", "dark")
ROLES = ("heading", "body", "code")
KEYS = ("schema", "adapter", "contract", "scheme", "colors", "alternate", "fonts", "stylesheets", "pdf")
PDF_COLORS = ("band_background", "band_text", "accent")
PDF_RULE = "band_rule"
PDF_FONTS = {"heading_font": "heading", "body_font": "body", "code_font": "code"}
PDF_KEYS = ("band_background", "band_text", "band_rule", "accent", *PDF_FONTS)
# The order color options are written in; an adapter's other options follow by name.
COLOR_ORDER = ("header_background", "header_text", "header_rule", "accent", "accent_hover",
               "page_background", "text", "sidebar_background", "code_background")

COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")            # used with fullmatch
PATH_RE = re.compile(r"[A-Za-z0-9._/-]+")            # file names reach generated CSS
SCHEME_RE = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*:|//)")
FONT_FORMATS = {".woff2": "woff2", ".woff": "woff", ".ttf": "truetype", ".otf": "opentype"}
FAMILY_MAX = 80
NONE = "none"

RULE_MSG = "must be none or a mapping with color and width (1 to 8)"
WEIGHT_MSG = "must be one integer or [first, last], 1 to 1000"
NAME_MSG = "file name may use only letters, digits, and . _ / -"


# --- entities ------------------------------------------------------------------


@dataclass
class Face:
    file: str
    weight: tuple[int, int]
    style: str = "normal"


@dataclass
class Font:
    family: str
    license: str
    files: list[Face]


@dataclass
class Rule:
    color: str
    width: int


@dataclass
class Theme:
    """A project theme. A rule value is a Rule or the string "none"."""
    adapter: str
    contract: int
    scheme: str = "light"
    colors: dict[str, Any] = field(default_factory=dict)
    alternate: dict[str, Any] = field(default_factory=dict)
    fonts: dict[str, Font] = field(default_factory=dict)
    stylesheets: list[str] = field(default_factory=list)
    pdf: dict[str, Any] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        """True when the theme sets nothing: it then changes no output."""
        return not (self.colors or self.alternate or self.fonts or self.stylesheets or self.pdf)


@dataclass
class Option:
    """One color option an adapter declares, with its source in a design intent."""
    name: str
    type: str = "color"             # color or rule
    source: str | None = None       # the intent role (`from`); None: the mapping cannot set it
    shade: float | None = None
    contrast: str | None = None
    default: str | None = None


@dataclass
class AdapterTheme:
    format: str
    contract: int
    alternate: bool
    colors: dict[str, Option]


# --- the adapter's theme block -----------------------------------------------------


def exists(root: Path) -> bool:
    """True when the guide at root has a project theme."""
    return (Path(root) / THEME_FILE).is_file()


def load_adapter_theme(path: Path) -> AdapterTheme | None:
    """The `theme` block of an adapter.yaml; None when the adapter supports no theme."""
    data = yaml.safe_load(Path(path).read_text())
    block = data.get("theme") if isinstance(data, dict) else None
    if not isinstance(block, dict):
        return None
    colors = {name: Option(name=name, type=opt.get("type", "color"), source=opt.get("from"),
                           shade=opt.get("shade"), contrast=opt.get("contrast"), default=opt.get("default"))
              for name, opt in (block.get("colors") or {}).items()}
    return AdapterTheme(format=str(data.get("format")), contract=int(block["contract"]),
                        alternate=bool(block.get("alternate")), colors=colors)


# --- parsing -------------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _got(value: Any) -> str:
    """A value for a message, on one line."""
    if value is None:
        return "null"
    text = " ".join(str(value).split())
    return text if len(text) <= 120 else text[:117] + "..."


class _Parser:
    """Collects the problems of one theme file; where is the file's location in messages."""

    def __init__(self, base: Path, where: str):
        self.base, self.where = Path(base), where
        self.problems: Pairs = []

    def add(self, key: str, message: str) -> None:
        self.problems.append((f"{self.where}:{key}" if key else self.where, message))

    def mapping(self, value: Any, key: str, known: tuple[str, ...] | None = None) -> dict:
        """value as a mapping; missing values are {}, unknown keys are problems."""
        if value is None:
            return {}
        if not isinstance(value, dict):
            self.add(key, "must be a mapping")
            return {}
        if known is not None:
            for name in value:
                if name not in known:
                    self.add(f"{key}.{name}" if key else str(name), "unknown key")
        return value

    def color(self, value: Any, key: str) -> str | None:
        if not isinstance(value, str) or not COLOR_RE.fullmatch(value):
            self.add(key, f"must be a #rrggbb color (got {_got(value)})")
            return None
        return value.lower()

    def rule(self, value: Any, key: str) -> Rule | str | None:
        if value == NONE:
            return NONE
        if (isinstance(value, dict) and set(value) == {"color", "width"} and isinstance(value["color"], str)
                and COLOR_RE.fullmatch(value["color"]) and _is_int(value["width"]) and 1 <= value["width"] <= 8):
            return Rule(value["color"].lower(), value["width"])
        self.add(key, RULE_MSG)
        return None

    def path(self, value: Any, key: str, suffixes: tuple[str, ...], font: bool = False) -> str | None:
        """A path of an existing file inside the theme directory, with one of suffixes."""
        if font and isinstance(value, str) and SCHEME_RE.match(value):
            self.add(key, f"font must be a file inside theme/ (got {_got(value)})")
            return None
        if (not isinstance(value, str) or not value.strip() or SCHEME_RE.match(value) or value.startswith(("/", "~"))
                or ".." in PurePosixPath(value).parts or "\\" in value):
            self.add(key, f"must be a path inside theme/ (got {_got(value)})")
            return None
        if not PATH_RE.fullmatch(value):
            self.add(key, NAME_MSG)
            return None
        rel = PurePosixPath(value)
        if rel.suffix.lower() not in suffixes:
            self.add(key, f"must be a {', '.join(suffixes)} file (got {value})")
            return None
        path = self.base / rel
        if not path.is_file():
            self.add(key, f"file not found: {value}")
            return None
        if self.base.resolve() not in path.resolve().parents:
            self.add(key, f"must be a path inside theme/ (got {value})")
            return None
        return rel.as_posix()

    def colors(self, value: Any, key: str, adapter: AdapterTheme) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name, raw in self.mapping(value, key).items():
            option = adapter.colors.get(name) if isinstance(name, str) else None
            loc = f"{key}.{name}"
            if option is None:
                self.add(loc, f"not a theme option of the {adapter.format} adapter")
                continue
            parsed = self.rule(raw, loc) if option.type == "rule" else self.color(raw, loc)
            if parsed is not None:
                out[name] = parsed
        return out

    def font(self, value: Any, key: str) -> Font | None:
        before = len(self.problems)
        if value is None:
            value = {}                  # reported as a missing family
        value = self.mapping(value, key, ("family", "license", "files"))
        if len(self.problems) > before and not value:
            return None
        family = value.get("family")
        if (not isinstance(family, str) or not family.strip() or len(family) > FAMILY_MAX or not family.isprintable()
                or any(c in family for c in "\"'\\")):
            self.add(f"{key}.family", f"must be one line without quotes or backslashes, 1 to {FAMILY_MAX} characters "
                                      f"(got {_got(family)})")
            family = _got(family)
        family = family.strip()
        license_file = None
        if value.get("license") is None:
            self.add(f"{key}.license", f"font {family} has no license file")
        else:
            license_file = self.path(value["license"], f"{key}.license", (".txt", ".md"))
        faces: list[Face] = []
        files = value.get("files")
        if not isinstance(files, list) or not files:
            self.add(f"{key}.files", "must be a non-empty list")
            files = []
        for i, raw in enumerate(files):
            loc = f"{key}.files[{i}]"
            if isinstance(raw, str):    # a bare path or URL: name the real problem first
                self.path(raw, loc, tuple(FONT_FORMATS), font=True)
            raw = self.mapping(raw, loc, ("file", "weight", "style"))
            if not raw:
                continue
            path = self.path(raw.get("file"), f"{loc}.file", tuple(FONT_FORMATS), font=True)
            weight, style = raw.get("weight"), raw.get("style", "normal")
            span = [weight, weight] if _is_int(weight) else weight
            if not (isinstance(span, list) and len(span) == 2 and all(map(_is_int, span))
                    and 1 <= span[0] <= span[1] <= 1000):
                self.add(f"{loc}.weight", f"{WEIGHT_MSG} (got {_got(weight)})")
                span = [400, 400]
            if style not in ("normal", "italic"):
                self.add(f"{loc}.style", f"must be normal or italic (got {_got(style)})")
            if path is not None:
                faces.append(Face(path, (span[0], span[1]), style))
        if len(self.problems) > before:
            return None
        return Font(family, license_file, faces)

    def pdf(self, value: Any, roles: Any) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name, raw in self.mapping(value, "pdf", PDF_KEYS).items():
            loc = f"pdf.{name}"
            if name in PDF_COLORS:
                parsed = self.color(raw, loc)
            elif name == PDF_RULE:
                parsed = self.rule(raw, loc)
            elif name in PDF_FONTS:
                parsed = raw if isinstance(raw, str) and raw in roles else None
                if parsed is None:
                    self.add(loc, f"no such font role: {_got(raw)}")
            else:
                continue
            if parsed is not None:
                out[name] = parsed
        return out


def parse(data: Any, adapter: AdapterTheme, base: Path, where: str = THEME_FILE) -> tuple[Theme | None, Pairs]:
    """A theme.yaml's content as a Theme (None when it has problems) and its problems.

    base is the theme directory: every file the theme names must exist in it.
    """
    p = _Parser(base, where)
    if not isinstance(data, dict):
        return None, [(where, "must be a mapping")]
    p.mapping(data, "", KEYS)
    if data.get("schema") != SCHEMA or not _is_int(data.get("schema")):
        p.add("schema", f"unsupported schema version {_got(data.get('schema'))} (expected {SCHEMA})")
    name, contract = data.get("adapter"), data.get("contract")
    if name != adapter.format:
        p.add("adapter", f"theme is for {_got(name)}, the guide uses {adapter.format}")
        return None, p.problems         # every option would be reported against the wrong adapter
    if contract != adapter.contract or not _is_int(contract):
        p.add("contract", f"written for {name} theme contract {_got(contract)}, the toolkit has {adapter.contract}; "
                          "adopt the pack again with /guide:evolve --theme")
    scheme = data.get("scheme", "light")
    if scheme not in SCHEMES:
        p.add("scheme", f"must be light or dark (got {_got(scheme)})")
    colors = p.colors(data.get("colors"), "colors", adapter)
    alternate: dict[str, Any] = {}
    if data.get("alternate") and not adapter.alternate:
        p.add("alternate", f"the {adapter.format} adapter has one color scheme")
    else:
        alternate = p.colors(data.get("alternate"), "alternate", adapter)
    raw_fonts = p.mapping(data.get("fonts"), "fonts", ROLES)
    fonts = {role: font for role in ROLES if role in raw_fonts
             if (font := p.font(raw_fonts[role], f"fonts.{role}")) is not None}
    sheets = data.get("stylesheets")
    if sheets is not None and not isinstance(sheets, list):
        p.add("stylesheets", "must be a list")
        sheets = None
    stylesheets = [path for i, raw in enumerate(sheets or [])
                   if (path := p.path(raw, f"stylesheets[{i}]", (".css",))) is not None]
    pdf = p.pdf(data.get("pdf"), raw_fonts)
    if p.problems:
        return None, p.problems
    return Theme(adapter=name, contract=contract, scheme=scheme, colors=colors, alternate=alternate, fonts=fonts,
                 stylesheets=stylesheets, pdf=pdf), []


# --- the canonical theme.yaml text -----------------------------------------------------


def _ordered(colors: dict[str, Any]) -> list[str]:
    known = [name for name in COLOR_ORDER if name in colors]
    return known + sorted(set(colors) - set(known))


def _scalar(value: Any) -> str:
    if isinstance(value, Rule):
        return f'{{color: "{value.color}", width: {value.width}}}'
    if isinstance(value, str) and value.startswith("#"):
        return f'"{value}"'
    return str(value)


def dump(theme: Theme) -> str:
    """The canonical theme.yaml text of a theme: stable key order, colors quoted, options
    that are not set left out. The same theme always gives the same bytes."""
    lines = [f"schema: {SCHEMA}", f"adapter: {theme.adapter}", f"contract: {theme.contract}",
             f"scheme: {theme.scheme}"]
    for key in ("colors", "alternate"):
        values = getattr(theme, key)
        if values:
            lines.append(f"{key}:")
            lines += [f"  {name}: {_scalar(values[name])}" for name in _ordered(values)]
    if theme.fonts:
        lines.append("fonts:")
        for role in ROLES:
            font = theme.fonts.get(role)
            if font is None:
                continue
            lines += [f"  {role}:", f"    family: {json.dumps(font.family, ensure_ascii=False)}",
                      f"    license: {font.license}", "    files:"]
            for face in font.files:
                lo, hi = face.weight
                weight = str(lo) if lo == hi else f"[{lo}, {hi}]"
                lines.append(f"      - {{file: {face.file}, weight: {weight}, style: {face.style}}}")
    if theme.stylesheets:
        lines.append("stylesheets:")
        lines += [f"  - {path}" for path in theme.stylesheets]
    if theme.pdf:
        lines.append("pdf:")
        lines += [f"  {name}: {_scalar(theme.pdf[name])}" for name in PDF_KEYS if name in theme.pdf]
    return "\n".join(lines) + "\n"
