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

Usage:
  uv run tools/guide/theme.py validate [--root DIR]
      one `location: message` line per problem (exit 1), then `location: warning: ...` lines
  uv run tools/guide/theme.py glyphs [--root DIR]
      the font problems only (used by the scripts that run without fontTools)
  uv run tools/guide/theme.py apply-gfm OUT [--root DIR]
      applies the theme to the pages pandoc/render.sh rendered into OUT (gfm)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import posixpath
import re
import reprlib
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from xml.parsers import expat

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
    default_dark: str | None = None     # in a dark scheme, when the backend has one

    def default_in(self, scheme: str) -> str | None:
        """Today's value in a scheme; a backend without a dark one keeps its page as it is."""
        return self.default_dark if scheme == "dark" and self.default_dark is not None else self.default


@dataclass
class Gap:
    """An option the mapping of a design intent cannot set, and why."""
    option: str                     # "alternate.<option>" for the second scheme
    reason: str
    value: str = ""                 # the pack's color that was left out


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
                           shade=opt.get("shade"), contrast=opt.get("contrast"), default=opt.get("default"),
                           default_dark=opt.get("default_dark"))
              for name, opt in (block.get("colors") or {}).items()}
    return AdapterTheme(format=str(data.get("format")), contract=int(block["contract"]),
                        alternate=bool(block.get("alternate")), colors=colors)


# --- parsing -------------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def printable(text: str) -> str:
    """Text for a terminal or a log: control characters, which untrusted files may hold,
    are shown as escapes."""
    return "".join(c if c.isprintable() or c == "\t" else c.encode("unicode_escape").decode("ascii") for c in text)


_SHORT = reprlib.Repr()                 # never expands what YAML aliases repeat
_SHORT.maxlevel, _SHORT.maxlist, _SHORT.maxtuple, _SHORT.maxdict = 2, 4, 4, 4


def _got(value: Any) -> str:
    """A value for a message, on one line."""
    if value is None:
        return "null"
    try:
        text = _SHORT.repr(value) if isinstance(value, (dict, list, tuple, set)) else str(value)
    except ValueError:                  # Python prints no integer of more than 4300 digits
        return "a number"
    text = printable(" ".join(text.split()))
    return text if len(text) <= 120 else text[:117] + "..."


def load_yaml(text: str) -> Any:
    """The data of an untrusted YAML text. Every failure is a yaml.YAMLError: the library
    itself raises many others, for example for `!!timestamp abc` or thousands of brackets."""
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        raise
    except (ValueError, ArithmeticError, RecursionError, AttributeError, LookupError, TypeError) as err:
        raise yaml.YAMLError(f"a value cannot be read: {type(err).__name__}") from err


class _Parser:
    """Collects the problems of one theme or intent file; where is the file's location in
    messages. Without base (an intent from a catalog index) no file is looked up."""

    def __init__(self, base: Path | None, where: str):
        self.base, self.where = Path(base) if base is not None else None, where
        self.problems: Pairs = []

    def add(self, key: str, message: str) -> None:
        self.problems.append((printable(f"{self.where}:{key}" if key else self.where), message))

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
                    self.add(f"{key}.{_got(name)}" if key else _got(name), "unknown key")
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
        if self.base is None:
            return rel.as_posix()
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
            loc = f"{key}.{_got(name)}"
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
            if not isinstance(raw, dict) or not raw:
                self.add(loc, "must be a mapping with file and weight")
                continue
            raw = self.mapping(raw, loc, ("file", "weight", "style"))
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
            loc = f"pdf.{_got(name)}"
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


# --- stylesheets (research R11) ------------------------------------------------------

REF_FUNCTIONS = ("url", "src", "image-set", "-webkit-image-set")    # a string in them is a reference
# Functions that put a value from elsewhere into one of them, so its target is unknown.
DYNAMIC_FUNCTIONS = ("var", "env", "attr", "if", "inherit", "random-item")
HEX = "0123456789abcdefABCDEF"
NUMBER_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
MAX_NESTING = 100
# The non-ASCII characters that may be part of a name. Older browsers take every one, newer
# ones only these, so any other outside a string or comment cannot be read reliably.
NAME_CHARS_RE = re.compile("[\u00b7\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u037d\u037f-\u1fff\u200c\u200d\u203f\u2040"
                           "\u2070-\u218f\u2c00-\u2fef\u3001-\ud7ff\uf900-\ufdcf\ufdf0-\ufffd\U00010000-\U0010ffff]")


class _Css:
    """The tokens of a stylesheet that can load something (CSS Syntax Level 3).

    Escapes are decoded inside the token they belong to, so an escape never starts a
    comment or a string, and a string never hides a comment. strict raises ValueError for
    what a browser would repair (an unterminated comment or string, a bad URL); without
    it, as for SVG attributes that hold plain text, the scan goes on.
    """

    def __init__(self, text: str, strict: bool = True):
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n").replace("\0", "\ufffd")
        self.text, self.strict, self.i = text.removeprefix("\ufeff"), strict, 0
        self.refs: list[tuple[str, str]] = []           # (import or url, target)

    def fail(self, reason: str) -> None:
        if self.strict:
            raise ValueError(reason)

    def peek(self, offset: int = 0) -> str:
        i = self.i + offset
        return self.text[i] if i < len(self.text) else ""

    def valid_escape(self, offset: int = 0) -> bool:
        return self.peek(offset) == "\\" and self.peek(offset + 1) not in ("\n", "")

    @staticmethod
    def name_start(ch: str) -> bool:
        return ch.isascii() and ch.isalpha() or ch == "_" or ch >= "\x80"

    def ident_starts(self) -> bool:
        if self.peek() == "-":
            return self.name_start(self.peek(1)) or self.peek(1) == "-" or self.valid_escape(1)
        return self.name_start(self.peek()) or self.valid_escape()

    def escape(self) -> str:
        """The character of the escape at the position after the backslash."""
        digits = ""
        while len(digits) < 6 and self.peek() and self.peek() in HEX:
            digits += self.peek()
            self.i += 1
        if not digits:
            ch = self.peek()
            self.i += 1
            return ch
        if self.peek() and self.peek() in " \t\n":
            self.i += 1
        code = int(digits, 16)
        return chr(code) if 0 < code <= 0x10FFFF and not 0xD800 <= code <= 0xDFFF else "\ufffd"

    def name(self) -> str:
        out = ""
        while self.peek():
            ch = self.peek()
            if self.name_start(ch) or ch.isascii() and ch.isdigit() or ch == "-":
                if not ch.isascii() and not NAME_CHARS_RE.match(ch):
                    self.fail(f"U+{ord(ch):04X} outside a string")
                out += ch
                self.i += 1
            elif self.valid_escape():
                self.i += 1
                out += self.escape()
            else:
                break
        return out

    def string(self) -> str:
        quote, out = self.peek(), ""
        self.i += 1
        while True:
            ch = self.peek()
            if not ch:
                self.fail("unterminated string")
                return out
            if ch == "\n":
                self.fail("line break in a string")
                return out
            self.i += 1
            if ch == quote:
                return out
            if ch != "\\":
                out += ch
            elif self.peek() == "\n":
                self.i += 1
            elif self.peek():
                out += self.escape()

    def space(self) -> None:
        while self.peek() and self.peek() in " \t\n":
            self.i += 1

    def url(self) -> str | None:
        """An unquoted url token after `url(`; None for a bad one."""
        out = ""
        while True:
            ch = self.peek()
            if not ch:
                self.fail("unterminated url()")
                return out
            if ch in " \t\n":
                self.space()
                if self.peek() in (")", ""):
                    continue
                break
            if ch == ")":
                self.i += 1
                return out
            if ch in "\"'(" or ord(ch) < 0x20 or ord(ch) == 0x7F:
                break
            if ch == "\\":
                if not self.valid_escape():
                    break
                self.i += 1
                out += self.escape()
            else:
                out += ch
                self.i += 1
        self.fail("malformed url()")
        while self.peek() and self.peek() != ")":        # the remnants of a bad url
            if self.valid_escape():
                self.i += 1
                self.escape()
            else:
                self.i += 1
        self.i += 1
        return None

    def scan(self) -> list[tuple[str, str]]:
        open_blocks: list[str] = []                      # function names, "(", "[", "{"
        referring = 0                                    # how many of them take a reference
        importing = False                                # between @import and its target
        closers = {")": lambda top: top not in ("[", "{"), "]": lambda top: top == "[", "}": lambda top: top == "{"}

        def add(target: str) -> None:
            nonlocal importing
            self.refs.append(("import" if importing else "url", target))
            importing = False

        def enter(block: str) -> None:
            nonlocal referring
            if len(open_blocks) >= MAX_NESTING:          # also for what is not strict: nothing sane does it
                raise ValueError(f"more than {MAX_NESTING} nested blocks")
            open_blocks.append(block)
            referring += block in REF_FUNCTIONS

        while ch := self.peek():
            if ch == "/" and self.peek(1) == "*":
                end = self.text.find("*/", self.i + 2)
                if end < 0:
                    self.fail("unterminated comment")
                    break
                self.i = end + 2
            elif self.text.startswith("<!--", self.i):   # one token: what follows starts anew
                self.i += 4
            elif ch in "\"'":
                value = self.string()
                if importing or (referring and open_blocks[-1] != "type"):
                    add(value)
            elif ch == "@":
                self.i += 1
                if not self.ident_starts():
                    continue
                keyword = self.name().lower()
                importing = keyword == "import"
                if keyword == "charset" and self.text[self.i:self.i + 8].lower() not in (' "utf-8"', " 'utf-8'"):
                    self.fail("@charset other than utf-8")
            elif ch == "#":
                self.i += 1
                self.name()
            elif ch.isascii() and ch.isdigit():
                self.i = NUMBER_RE.match(self.text, self.i).end()
                if self.ident_starts():                  # the unit; `1url(` is no url()
                    self.name()
            elif self.ident_starts():
                name = self.name().lower()
                if self.peek() != "(":
                    continue
                self.i += 1
                if name == "url":
                    start = self.i
                    self.space()
                    if self.peek() not in ("\"", "'"):
                        if (target := self.url()) is not None:
                            add(target)
                        continue
                    self.i = start
                if referring and (name in DYNAMIC_FUNCTIONS or name.startswith("--")):
                    add(f"{name}()")
                enter(name)
            else:
                self.i += 1
                if ch in "([{":
                    if ch == "{" and not open_blocks:
                        importing = False
                    enter(ch)
                elif ch in closers:
                    if open_blocks and closers[ch](open_blocks[-1]):
                        referring -= open_blocks.pop() in REF_FUNCTIONS
                elif ch == ";" and not open_blocks:
                    importing = False
        return self.refs


def css_references(text: str) -> list[str]:
    """Everything a stylesheet refers to: `@import` targets, `url()` and `src()`, and the
    strings inside `image-set()`. A function such as var() inside one of them is listed as
    `var()`, because its target is unknown. Raises ValueError(reason) for unreadable CSS."""
    return [target for _, target in _Css(text).scan()]


# --- files of a theme (FR-007, FR-008, FR-012) -------------------------------------------

SHEETS, LICENSES, DATA = (".css",), (".txt", ".md"), (".yaml", ".yml", ".json")
IMAGES = (".svg", ".png", ".jpg", ".webp")
ALLOWED = (*SHEETS, *FONT_FORMATS, *LICENSES, *DATA, *IMAGES)
XHTML = "http://www.w3.org/1999/xhtml"
LINKS_MSG = "links are not allowed in a theme"


def _reference_problem(target: str, holder: str, base: Path, suffixes: tuple[str, ...] = ()) -> str | None:
    """The message for a reference in the file holder (relative to base) that does not
    lead to a file inside base; suffixes limits the file type."""
    message = f"reference to {_got(target)}; only files inside theme/ are allowed"
    path = re.split(r"[?#]", target, maxsplit=1)[0]
    if not path or not PATH_RE.fullmatch(path) or path.startswith("/"):
        return message
    rel = posixpath.normpath(posixpath.join(posixpath.dirname(holder), path))
    if rel.startswith("../") or rel == ".." or not (base / rel).is_file():
        return message
    if suffixes and PurePosixPath(rel).suffix.lower() not in suffixes:
        return message
    return None


def _css_problems(text: str, holder: str, base: Path, svg: bool = False, strict: bool = True) -> list[str]:
    """Problems of a stylesheet (or, with svg, of CSS inside an SVG file, where a
    reference to a fragment stays in the same file)."""
    try:
        refs = _Css(text, strict).scan()
    except ValueError as err:
        return [f"cannot be read as CSS ({err})"]
    out = []
    for kind, target in refs:
        if svg and kind == "url" and target.startswith("#"):
            continue
        problem = _reference_problem(target, holder, base, SHEETS if kind == "import" else ())
        if problem:
            out.append(problem)
    return out


def _local(name: str) -> tuple[str, str]:
    """(namespace, local name) of an ElementTree name."""
    space, _, local = name[1:].partition("}") if name.startswith("{") else ("", "", name)
    return space, local


def svg_problems(path: Path, base: Path) -> list[str]:
    """Code and references in an SVG file that a theme must not have (base: the theme)."""
    path, base = Path(path), Path(base)
    data = path.read_bytes()
    out: list[str] = []
    parser = expat.ParserCreate()

    def doctype(*_: Any) -> None:
        raise ValueError("DOCTYPE is not allowed in an SVG file")

    parser.StartDoctypeDeclHandler = doctype            # before any entity can expand
    parser.ProcessingInstructionHandler = lambda name, _: out.append(
        f"processing instruction {_got(name)} is not allowed in an SVG file")
    try:
        parser.Parse(data, True)
        root = ET.fromstring(data)
    except ValueError as err:
        return [str(err)]
    except (expat.ExpatError, ET.ParseError, LookupError) as err:
        return [f"cannot be read as SVG ({err})"]
    if _local(root.tag)[1] != "svg":
        return out + [f"cannot be read as SVG (the root element is {_got(_local(root.tag)[1])})"]
    holder = path.relative_to(base).as_posix()
    for element in root.iter():
        space, name = _local(element.tag)
        if name.lower() in ("script", "foreignobject") or space == XHTML:
            out.append(f"<{name}> is not allowed in an SVG file")
            continue
        if name.lower() == "style" and len(element):    # browsers read its own text only
            out.append(f"<{name}> with elements in it is not allowed in an SVG file")
        elif name.lower() == "style":
            out += _css_problems("".join(element.itertext()), holder, base, svg=True)
        for raw, value in element.attrib.items():
            attr = _local(raw)[1]
            if attr.lower().startswith("on") or attr.lower() in ("base", "ping"):
                out.append(f"attribute {attr} is not allowed in an SVG file")
            elif attr.lower() == "href":
                target = value.strip()
                if target and not target.startswith("#") and (p := _reference_problem(target, holder, base)):
                    out.append(p)
            elif attr == "attributeName" and value.strip().rpartition(":")[2].lower() == "href":
                out.append(f"<{name}> of {_got(value.strip())} is not allowed in an SVG file")
            else:                       # an animation's values are a list, each read on its own
                for part in value.split(";") if attr == "values" else [value]:
                    out += _css_problems(part, holder, base, svg=True, strict=attr == "style")
    return out


def _svg_values(data: bytes) -> tuple[list[str], list[str]]:
    """The `href` values of an SVG file, and its other attribute values and style text as CSS;
    none for a file that svg_problems would refuse to read."""
    found: list[str] = []
    hrefs: list[str] = []
    styles: list[str] = []
    inside = False                                      # a <style> element
    parser = expat.ParserCreate()

    def doctype(*_: Any) -> None:
        raise ValueError("DOCTYPE")

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal inside
        inside = name.rpartition(":")[2].lower() == "style"
        for key, value in attributes.items():
            (hrefs if key.rpartition(":")[2].lower() == "href" else found).append(value.strip())

    parser.StartDoctypeDeclHandler = doctype            # before any entity can expand
    def end(_: str) -> None:
        nonlocal inside
        inside = False

    def characters(text: str) -> None:
        if inside:
            styles.append(text)

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = characters
    try:
        parser.Parse(data, True)
    except (ValueError, LookupError, expat.ExpatError):
        return [], []
    return hrefs, [*found, "".join(styles)]


def named_files(rel: str, data: bytes) -> set[str]:
    """The files of a theme directory that one of its files (rel) names: the fonts, licenses,
    and stylesheets of theme.yaml, and what a stylesheet or an SVG file refers to. The file
    may be anything; whether the names are allowed and exist is for check_guide to say."""
    names: list[tuple[str, Any]] = []                   # (directory, name)
    suffix = PurePosixPath(rel).suffix.lower()
    if rel == "theme.yaml":
        try:
            theme = load_yaml(data.decode("utf-8"))
        except (ValueError, yaml.YAMLError):
            return set()
        theme = theme if isinstance(theme, dict) else {}
        sheets, fonts = theme.get("stylesheets"), theme.get("fonts")
        names += [("", sheet) for sheet in sheets] if isinstance(sheets, list) else []
        for font in (fonts.get(role) for role in ROLES) if isinstance(fonts, dict) else []:
            if isinstance(font, dict):
                faces = font.get("files") if isinstance(font.get("files"), list) else []
                names += [("", font.get("license")), *(("", f.get("file")) for f in faces if isinstance(f, dict))]
    elif suffix in (*SHEETS, ".svg"):
        hrefs, texts = _svg_values(data) if suffix == ".svg" else ([], [data.decode("utf-8", errors="replace")])
        names += [(posixpath.dirname(rel), href) for href in hrefs]
        for text in texts:
            try:
                names += [(posixpath.dirname(rel), target) for _, target in _Css(text, strict=False).scan()]
            except ValueError:
                continue
    out = set()
    for folder, name in names:
        path = re.split(r"[?#]", name, maxsplit=1)[0] if isinstance(name, str) and len(name) <= 1024 else ""
        if path and PATH_RE.fullmatch(path) and not path.startswith("/"):
            path = posixpath.normpath(posixpath.join(folder, path))
            if path.split("/")[0] != "..":
                out.add(path)
    return out


def _walk(base: Path) -> tuple[list[str], list[str]]:
    """Files and symbolic links below base, as sorted relative paths (links are not followed)."""
    files, links = [], []
    for folder, dirs, names in os.walk(base):
        for name in sorted(dirs) + sorted(names):
            path = Path(folder) / name
            if path.is_symlink():
                links.append(path.relative_to(base).as_posix())
            elif name in names:
                files.append(path.relative_to(base).as_posix())
    return sorted(files), sorted(links)


def check_files(base: Path, prefix: str) -> Pairs:
    """Problems of the files below a theme directory; prefix names it in messages."""
    base = Path(base)
    if base.is_symlink():
        return [(prefix, LINKS_MSG)]
    files, links = _walk(base)
    out: Pairs = []

    def add(rel: str, message: str) -> None:
        out.append((printable(f"{prefix}/{rel}" if prefix else rel), message))

    for rel in links:
        add(rel, LINKS_MSG)
    licensed = {posixpath.dirname(rel) for rel in files if PurePosixPath(rel).suffix.lower() in LICENSES}
    for rel in files:
        path, suffix = base / rel, PurePosixPath(rel).suffix.lower()
        if suffix not in ALLOWED or not path.is_file():
            add(rel, "file type not allowed in a theme")
        elif not PATH_RE.fullmatch(rel):
            add(rel, NAME_MSG)
        elif rel.lower() == GENERATED_CSS:
            add(rel, f"{GENERATED_CSS} is generated; use another name")
        elif suffix in FONT_FORMATS and posixpath.dirname(rel) not in licensed:
            add(rel, f"font {PurePosixPath(rel).name} has no license file")
        elif suffix == ".css":
            try:
                text = path.read_bytes().decode("utf-8")
            except UnicodeDecodeError:
                add(rel, "cannot be read as CSS (not UTF-8 text)")
                continue
            for message in _css_problems(text, rel, base):
                add(rel, message)
        elif suffix == ".svg":
            for message in svg_problems(path, base):
                add(rel, message)
    return out


# --- colors ----------------------------------------------------------------------------

MIN_CONTRAST = 4.5


def _channels(color: str) -> list[int]:
    if not COLOR_RE.fullmatch(color):
        raise ValueError(f"not a #rrggbb color: {color!r}")
    return [int(color[i:i + 2], 16) for i in (1, 3, 5)]


def _hex(channels: list[float]) -> str:
    """A color from channel values, rounded half up and capped at 255."""
    return "#" + "".join(f"{min(255, int(c + 0.5)):02x}" for c in channels)


def shade(color: str, factor: float) -> str:
    """color with each channel times factor (0.75 gives the hover shade of spec 002)."""
    return _hex([c * factor for c in _channels(color)])


def hover_shade(accent: str, scheme: str) -> str:
    """The link hover color of an accent when a theme sets none: darker on a light page,
    lighter on a dark one."""
    return shade(accent, 1.25 if scheme == "dark" else 0.75)


def mix(color: str, other: str, share: float) -> str:
    """color with a share (0 to 1) of other mixed in."""
    return _hex([a * (1 - share) + b * share for a, b in zip(_channels(color), _channels(other))])


def contrast(a: str, b: str) -> float:
    """The WCAG 2 contrast ratio of two colors, 1 to 21."""
    def luminance(color: str) -> float:
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                  for c in (v / 255 for v in _channels(color))]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    low, high = sorted((luminance(a), luminance(b)))
    return (high + 0.05) / (low + 0.05)


def _is_background(name: str) -> bool:
    """Whether the text of a contrast pair is the other option (sidebar_background)."""
    return name.endswith("_background")


def _ratio(value: float) -> str:
    """A ratio for messages, rounded down, so a failing one never reads as 4.5:1."""
    return f"{math.floor(value * 10) / 10}:1"


# --- the theme of a guide -----------------------------------------------------------------

MIGRATE_MSG = f"colors and fonts come from {THEME_FILE}; run /guide:evolve --theme to migrate"
HOOK_FILE = "pandoc/render.sh"
HOOK_RE = re.compile(r"^[^#\n]*theme\.py\"? apply-gfm\b", re.M)


class _LenientLoader(yaml.SafeLoader):
    """mkdocs.yml may hold tags such as !ENV and !!python/name:, which MkDocs resolves."""


for _tag in ("!", "tag:yaml.org,2002:python/"):
    _LenientLoader.add_multi_constructor(_tag, lambda loader, suffix, node: None)


def _read_mapping(path: Path, loader: type = yaml.SafeLoader) -> dict:
    """A YAML mapping, {} when the file is missing or unreadable."""
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=loader)
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _guide(root: Path) -> tuple[dict, str]:
    """guide.yaml as a mapping and the guide's format."""
    data = _read_mapping(Path(root) / "guide.yaml")
    fmt = data.get("format")
    return data, fmt if isinstance(fmt, str) else "antora"


def guide_adapter(root: Path, fmt: str) -> AdapterTheme | None:
    """The theme block of the guide's vendored adapter descriptor, or of the plugin's
    source tree when the guide has none (tests)."""
    for path in (Path(root) / "tools" / "guide" / "adapter.yaml",
                 Path(__file__).resolve().parent.parent / "adapters" / fmt / "adapter.yaml"):
        if path.is_file():
            return load_adapter_theme(path)
    return None


def _load(root: Path, adapter: AdapterTheme) -> tuple[Theme | None, Pairs]:
    base = Path(root) / THEME_DIR
    try:
        data = load_yaml((base / "theme.yaml").read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as err:
        return None, [(THEME_FILE, f"cannot be read as YAML ({_got(err)})")]
    return parse(data, adapter, base)


def load(root: Path) -> Theme:
    """The project theme of a guide that passed check_guide. Raises ValueError otherwise."""
    adapter = guide_adapter(root, _guide(root)[1])
    if adapter is None:
        raise ValueError(f"{THEME_FILE}: not supported by the guide's adapter")
    theme, problems = _load(root, adapter)
    if theme is None:
        raise ValueError("\n".join(f"{loc}: {msg}" for loc, msg in problems))
    return theme


def sets_palette(theme: Theme) -> bool:
    """True when a MkDocs theme replaces Material's palette (colors, or the dark scheme)."""
    return not theme.empty and bool(theme.colors or theme.alternate or theme.scheme == "dark")


def _warnings(root: Path, theme: Theme, adapter: AdapterTheme) -> Pairs:
    out: Pairs = []
    other = "dark" if theme.scheme == "light" else "light"
    for key, scheme in (("colors", theme.scheme), ("alternate", other)):
        values = getattr(theme, key)
        for name, option in adapter.colors.items():
            if option.contrast is None or not (name in values or option.contrast in values):
                continue
            back = adapter.colors[option.contrast]
            pair = values.get(name, option.default_in(scheme)), values.get(back.name, back.default_in(scheme))
            if None not in pair and (ratio := contrast(*pair)) < MIN_CONTRAST:
                front, behind = (back.name, name) if _is_background(name) else (name, back.name)
                out.append((f"{THEME_FILE}:{key}.{name}",
                            f"contrast {_ratio(ratio)} of {front} on {behind} is below {MIN_CONTRAST}:1"))
    if adapter.format == "mkdocs":
        own = _read_mapping(Path(root) / "mkdocs.yml", _LenientLoader).get("theme")
        for key, replaced in (("palette", sets_palette(theme)), ("font", bool(theme.fonts))):
            if replaced and isinstance(own, dict) and key in own:
                out.append((f"mkdocs.yml:theme.{key}", "replaced by the project theme"))
    return out


def check_guide(root: Path) -> tuple[Pairs, Pairs]:
    """Problems and warnings of a guide's project theme; both empty without one."""
    root = Path(root)
    data, fmt = _guide(root)
    if not data:
        return [], []                       # guidecfg.py reports the missing guide.yaml
    if not exists(root):
        return ([("guide.yaml:theme", f"{THEME_FILE} not found")] if data.get("theme") is not None else []), []
    adapter = guide_adapter(root, fmt)
    if adapter is None:
        return [(THEME_FILE, f"not supported by the {fmt} adapter")], []
    problems = check_files(root / THEME_DIR, THEME_DIR)
    theme = None
    if not any(msg == LINKS_MSG for _, msg in problems):    # never read through a link
        theme, more = _load(root, adapter)
        problems += more
    branding = data.get("branding")
    for key in ("theme", "color"):
        if isinstance(branding, dict) and branding.get(key) is not None:
            problems.append((f"guide.yaml:branding.{key}", MIGRATE_MSG))
    if fmt == "gfm":
        script = root / HOOK_FILE
        if not script.is_file() or not HOOK_RE.search(script.read_text(errors="replace")):
            problems.append((HOOK_FILE, "does not apply the project theme; run /guide:evolve --theme"))
    if problems or theme is None:
        return problems, []
    return glyph_problems(root), _warnings(root, theme, adapter)


# --- fonts and glyphs (FR-009, research R8) ------------------------------------------------

WORDMARK_WEIGHT, LOGO_TEXT_WEIGHT = 500, 700            # as in branding.py


def logo_font(theme: Theme) -> Font | None:
    """The font of the Antora logo text: heading, else body."""
    return theme.fonts.get("heading") or theme.fonts.get("body")


def closest_face(font: Font, weight: int) -> Face:
    """The upright face that covers weight, else the one closest to it (italic faces only
    when the font has no upright one)."""
    faces = [f for f in font.files if f.style == "normal"] or font.files
    return min(faces, key=lambda f: max(f.weight[0] - weight, weight - f.weight[1], 0))


def _have_fonttools(files: list[str]) -> bool:
    """Whether fontTools can read these font files here. For WOFF2 it needs brotli, which is
    missing in a MkDocs environment where another package brought plain fontTools."""
    try:
        from fontTools.ttLib import woff2
    except ImportError:
        return False
    return woff2.haveBrotli or not any(PurePosixPath(file).suffix.lower() == ".woff2" for file in files)


def _characters(path: Path) -> set[int] | None:
    """The code points of a font file; None when fontTools cannot read it."""
    from fontTools.ttLib import TTFont
    try:
        with TTFont(path, lazy=True) as font:
            return set(font.getBestCmap())
    except Exception:       # noqa: BLE001 - a broken file fails in many ways
        return None


def glyph_problems(root: Path) -> Pairs:
    """Theme fonts that cannot be read, and characters of the Antora wordmark or logo_text
    the theme's logo font has no glyph for. Expects a theme without other problems."""
    root = Path(root)
    data, fmt = _guide(root)
    theme = load(root)
    if not theme.fonts:
        return []
    files = sorted({face.file for font in theme.fonts.values() for face in font.files})
    if not _have_fonttools(files):
        return _glyphs_with_uv(root)
    problems: Pairs = []
    characters: dict[str, set[int]] = {}
    for file in files:
        found = _characters(root / THEME_DIR / file)
        if found is None:
            problems.append((f"{THEME_DIR}/{file}", "not a readable font"))
        else:
            characters[file] = found
    font, branding = logo_font(theme), data.get("branding")
    if problems or fmt != "antora" or font is None or not isinstance(branding, dict):
        return problems
    for key, weight in (("wordmark", WORDMARK_WEIGHT), ("logo_text", LOGO_TEXT_WEIGHT)):
        if branding.get(key) is None:
            continue
        known = characters[closest_face(font, weight).file]
        for ch in dict.fromkeys(str(branding[key]).strip()):
            if ord(ch) not in known:
                problems.append((f"guide.yaml:branding.{key}",
                                 f'no glyph for "{ch}" (U+{ord(ch):04X}) in {font.family}'))
    return problems


def _glyphs_with_uv(root: Path) -> Pairs:
    """glyph_problems() in a process that has fontTools: guidecfg.py, check.py, and the
    MkDocs macros run without it."""
    cmd = ["uv", "run", "--quiet", str(Path(__file__).resolve()), "glyphs", "--root", str(root)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as err:
        return [(THEME_FILE, f"cannot check the fonts ({err})")]
    if proc.returncode not in (0, 1) or (proc.returncode == 1 and not proc.stdout.strip()):
        return [(THEME_FILE, f"cannot check the fonts ({_got(proc.stderr)})")]
    return [(loc, msg) for loc, _, msg in (line.partition(": ") for line in proc.stdout.splitlines()) if msg]


# --- the design intent of a theme pack and its mapping (research R3) -----------------------------

INTENT_ROLES = ("header_background", "header_text", "accent", "rule", "page_background", "text", "surface")
INTENT_KEYS = ("schema", "description", "scheme", "colors", "alternate", "fonts")


def parse_intent(data: Any, base: Path | None, where: str = "intent.yaml") -> tuple[dict | None, Pairs]:
    """A pack's intent.yaml as {scheme, colors, alternate, fonts, description} (None when it
    has problems) and its problems. base is the pack directory; None skips the font files."""
    if not isinstance(data, dict):
        return None, [(where, "must be a mapping")]
    p = _Parser(base, where)
    p.mapping(data, "", INTENT_KEYS)
    if data.get("schema") != SCHEMA or not _is_int(data.get("schema")):
        p.add("schema", f"unsupported schema version {_got(data.get('schema'))} (expected {SCHEMA})")
    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        p.add("description", "must be text")
    scheme = data.get("scheme")
    if scheme not in SCHEMES:
        p.add("scheme", f"must be light or dark (got {_got(scheme)})")
    out: dict[str, Any] = {"scheme": scheme, "description": description}
    for key in ("colors", "alternate"):
        raw = p.mapping(data.get(key), key, INTENT_ROLES)
        out[key] = {}
        if key == "alternate" and not raw:
            continue
        for role in INTENT_ROLES:
            if raw.get(role) is None:
                p.add(f"{key}.{role}", "required")
            else:
                out[key][role] = (p.rule if role == "rule" else p.color)(raw[role], f"{key}.{role}")
    fonts = p.mapping(data.get("fonts"), "fonts", ROLES)
    out["fonts"] = {}
    for role in ROLES:
        if fonts.get(role) is None:
            p.add(f"fonts.{role}", "required")
        else:
            out["fonts"][role] = p.font(fonts[role], f"fonts.{role}")
    return (None, p.problems) if p.problems else (out, [])


def _map_colors(colors: dict, scheme: str, adapter: AdapterTheme) -> tuple[dict[str, Any], list[Gap]]:
    values: dict[str, Any] = {}
    gaps: list[Gap] = []
    for name, option in adapter.colors.items():
        if option.source is None:
            gaps.append(Gap(name, "no source"))
            continue
        value = colors[option.source]
        if option.shade is not None:        # darker on a light page means lighter on a dark one
            value = shade(value, option.shade if scheme == "light" else 2 - option.shade)
        values[name] = value
    unreadable = []
    for name, option in adapter.colors.items():
        if name in values and option.contrast in values:
            ratio = contrast(values[name], values[option.contrast])
            if ratio < MIN_CONTRAST:
                unreadable.append(name)
                word = "with" if _is_background(name) else "on"
                gaps.append(Gap(name, f"contrast {_ratio(ratio)} {word} {option.contrast}", values[name]))
    # A background was judged with the pack's text. When that text is open, the background is
    # too: a new text may be readable on the page and not on it.
    for name, option in adapter.colors.items():
        if name in values and name not in unreadable and option.contrast in unreadable:
            gaps.append(Gap(name, f"{option.contrast} is open", values[name]))
            unreadable.append(name)
    sources = {adapter.colors[name].source for name in unreadable}
    for name, option in adapter.colors.items():
        # A shade of an unreadable color goes as well: unset, it follows the color that fills
        # the gap (the link hover color).
        if name in unreadable or (option.shade is not None and option.source in sources):
            values.pop(name, None)
    return values, gaps


def map_intent(intent: dict, adapter: AdapterTheme) -> tuple[Theme, list[Gap]]:
    """The project theme an adapter makes of a design intent (parse_intent), and the options
    it cannot set. The same intent always gives the same theme."""
    scheme = intent["scheme"]
    colors, gaps = _map_colors(intent["colors"], scheme, adapter)
    alternate: dict[str, Any] = {}
    if adapter.alternate and intent["alternate"]:
        alternate, more = _map_colors(intent["alternate"], "dark" if scheme == "light" else "light", adapter)
        gaps += [Gap(f"alternate.{gap.option}", gap.reason, gap.value) for gap in more]
    roles = intent["colors"]
    pdf: dict[str, Any] = {"band_background": roles["header_background"], "band_rule": roles["rule"]}
    if contrast(roles["header_text"], roles["header_background"]) >= MIN_CONTRAST:
        pdf["band_text"] = roles["header_text"]             # else the printer takes black or white
    if contrast(roles["accent"], "#ffffff") >= MIN_CONTRAST:    # the PDF page is white
        pdf["accent"] = roles["accent"]
    pdf.update(PDF_FONTS)
    return Theme(adapter=adapter.format, contract=adapter.contract, scheme=scheme, colors=colors, alternate=alternate,
                 fonts=dict(intent["fonts"]), pdf=pdf), gaps


# --- output shared by the adapters ------------------------------------------------------------

# What a font role falls back to. Never a Red Hat font: a theme that sets a font replaces
# the backend's fonts (research R7).
GENERIC = {"heading": 'system-ui, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif',
           "body": 'system-ui, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif',
           "code": "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"}
PDF_INFO = "build/theme/theme.json"


def font_stack(theme: Theme, role: str) -> str:
    """The CSS font-family value of a role: its font, for headings else the body font, then
    generic system fonts."""
    font = theme.fonts.get(role) or (theme.fonts.get("body") if role == "heading" else None)
    return f'"{font.family}", {GENERIC[role]}' if font else GENERIC[role]


def _faces(theme: Theme) -> list[tuple[str, Face]]:
    """(family, face) of every font file, each once (roles may share a font)."""
    out: list[tuple[str, Face]] = []
    for role in ROLES:
        font = theme.fonts.get(role)
        for face in font.files if font else []:
            if (font.family, face) not in out:
                out.append((font.family, face))
    return out


def font_face_css(theme: Theme, prefix: str = "") -> str:
    """The @font-face rules of a theme; prefix is the path from the stylesheet to the theme
    files ("" for guide-theme.css, which sits among them)."""
    lines = []
    for family, face in _faces(theme):
        lo, hi = face.weight
        weight = str(lo) if lo == hi else f"{lo} {hi}"
        kind = FONT_FORMATS[PurePosixPath(face.file).suffix.lower()]
        lines.append(f'@font-face {{ font-family: "{family}"; src: url("{prefix}{face.file}") format("{kind}"); '
                     f"font-weight: {weight}; font-style: {face.style}; font-display: swap; }}\n")
    return "".join(lines)


def published_files(base: Path) -> list[str]:
    """The files of a theme directory that belong into the built site: all but the data
    files (licenses travel with their fonts)."""
    return [rel for rel in _walk(Path(base))[0]
            if PurePosixPath(rel).suffix.lower() in ALLOWED and PurePosixPath(rel).suffix.lower() not in DATA]


def copy_files(root: Path, dest: Path) -> None:
    """Copy the published theme files of a guide to dest, keeping their relative paths."""
    base = Path(root) / THEME_DIR
    for rel in published_files(base):
        target = Path(dest) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base / rel, target)


def pdf_info(root: Path, theme: Theme) -> dict:
    """The resolved PDF values; None for a value the PDF printer leaves as it is."""
    base = Path(root).resolve() / THEME_DIR

    def rule(value: Any) -> dict | None:
        return {"color": value.color, "width": value.width} if isinstance(value, Rule) else None

    fonts = {}
    for key, role in PDF_FONTS.items():
        font = theme.fonts.get(theme.pdf.get(key, ""))
        fonts[role] = {"family": font.family,
                       "faces": [{"file": str(base / f.file), "weight": list(f.weight), "style": f.style}
                                 for f in font.files]} if font else None
    return {"band": {"background": theme.pdf.get("band_background") or theme.colors.get("header_background"),
                     "text": theme.pdf.get("band_text"), "rule": rule(theme.pdf.get("band_rule"))},
            "accent": theme.pdf.get("accent"), "fonts": fonts}


def write_pdf_info(root: Path, theme: Theme) -> Path:
    """Write build/theme/theme.json for tools/guide/print-pdf.mjs. The file is renamed into
    place, so a build that runs at the same time never reads half of it."""
    path = Path(root).resolve() / PDF_INFO
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".theme-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(json.dumps(pdf_info(root, theme), indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return path


# --- gfm: the pages rendered by pandoc -----------------------------------------------------------

GFM_CSS, GFM_FILES = "_assets/page.css", "_assets/theme"
GFM_MARK = "/* Project theme: generated by tools/guide/theme.py from theme/theme.yaml; do not edit. */"
GFM_LINK_RE = re.compile(r'<link rel="stylesheet" href="((?:\.\./)*)_assets/page\.css"\s*/?>')


def gfm_css(theme: Theme) -> str:
    """The rules appended to page.css. Colors apply on screen only, as in the other formats."""
    colors, lines = theme.colors, [GFM_MARK]
    lines += font_face_css(theme, "theme/").splitlines()
    accent = colors.get("accent")
    hover = colors.get("accent_hover") or (hover_shade(accent, theme.scheme) if accent else None)
    for selector, prop, value in (("body", "background", colors.get("page_background")),
                                  ("body", "color", colors.get("text")), ("a", "color", accent),
                                  ("a:hover", "color", hover), ("pre", "background", colors.get("code_background"))):
        if value:
            lines.append(f"@media screen {{ {selector} {{ {prop}: {value}; }} }}")
    if theme.fonts:
        lines += [f"{selector} {{ font-family: {font_stack(theme, role)}; }}" for selector, role in
                  (("body", "body"), ("h1, h2, h3, h4, h5, h6", "heading"), ("pre, code", "code"))]
    return "\n".join(lines) + "\n"


def apply_gfm(root: Path, out: Path) -> None:
    """Apply the project theme to a view rendered by pandoc/render.sh: the rules go to the
    end of page.css, the files to _assets/theme/, and every page links the theme's own
    stylesheets after page.css. Doing it twice changes nothing."""
    theme = load(root)
    write_pdf_info(root, theme)
    page_css = Path(out) / GFM_CSS
    if theme.empty or GFM_MARK in page_css.read_text(encoding="utf-8"):
        return
    with page_css.open("a", encoding="utf-8") as css:
        css.write(gfm_css(theme))
    copy_files(root, Path(out) / GFM_FILES)
    if not theme.stylesheets:
        return
    for page in sorted(Path(out).rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        linked = GFM_LINK_RE.sub(lambda m: m.group(0) + "".join(
            f'\n  <link rel="stylesheet" href="{m.group(1)}{GFM_FILES}/{sheet}" />' for sheet in theme.stylesheets),
            text, count=1)
        if linked != text:
            page.write_text(linked, encoding="utf-8")


# --- CLI ------------------------------------------------------------------------------------


def exit_on_signals() -> None:
    """End in the normal way when a script that has temporary directories or builds of its own
    is terminated or its terminal closes, so that they are cleaned up. uv passes a signal on
    that the terminal has sent as well: the second one must not stop the cleanup."""
    numbers = [getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name)]

    def stop(received: int, _: Any) -> None:
        for number in numbers:
            signal.signal(number, signal.SIG_IGN)
        sys.exit(128 + received)
    for number in numbers:
        if signal.getsignal(number) != signal.SIG_IGN:      # as nohup sets it
            signal.signal(number, stop)


def _print(problems: Pairs, warnings: Pairs, stream: Any = None) -> None:
    for loc, msg in problems:
        print(f"{loc}: {msg}", file=stream)
    for loc, msg in warnings:
        print(f"{loc}: warning: {msg}", file=stream)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The project theme of a guide")
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check theme/ and theme/theme.yaml")
    g = sub.add_parser("glyphs", help="check the theme's fonts and the logo's characters")
    a = sub.add_parser("apply-gfm", help="apply the theme to the rendered pages of a gfm guide")
    a.add_argument("out", type=Path, help="the directory pandoc/render.sh rendered into")
    for p in (v, g, a):
        p.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    if args.cmd == "glyphs":
        problems = glyph_problems(args.root)
        _print(problems, [])
        return 1 if problems else 0
    problems, warnings = check_guide(args.root)
    _print(problems, warnings, sys.stderr if args.cmd == "apply-gfm" else None)
    if problems:
        return 1
    if args.cmd == "apply-gfm":
        if exists(args.root):
            apply_gfm(args.root, args.out)
        return 0
    print("theme: OK" if exists(args.root) else "theme: none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
