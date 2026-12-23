"""Project themes (specs/010-theme-packs): adapter blocks, parsing, file scans, output, mapping."""
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
ADAPTERS = REPO / "guide" / "adapters"
FORMATS = ("antora", "mkdocs", "gfm")

# --- adapter blocks (contracts/adapter-theme.md) ---------------------------------------

COMMON = {"accent", "accent_hover", "page_background", "text"}
HEADER = {"header_background", "header_text", "header_rule"}
OPTIONS = {
    "antora": COMMON | HEADER | {"sidebar_background"},
    "mkdocs": COMMON | HEADER | {"code_background"},
    "gfm": COMMON | {"code_background"},
}
SOURCES = {"header_background": "header_background", "header_text": "header_text", "header_rule": "rule",
           "accent": "accent", "accent_hover": "accent", "page_background": "page_background", "text": "text",
           "sidebar_background": "surface", "code_background": "surface"}
CONTRAST = {"header_text": "header_background", "accent": "page_background", "text": "page_background"}


@pytest.mark.parametrize("fmt", FORMATS)
def test_adapter_blocks_match_contract(fmt):
    block = yaml.safe_load((ADAPTERS / fmt / "adapter.yaml").read_text())["theme"]
    assert block["contract"] == 1
    assert block["alternate"] is (fmt == "mkdocs")
    colors = block["colors"]
    assert set(colors) == OPTIONS[fmt]
    for name, option in colors.items():
        assert option["from"] == SOURCES[name]
        assert option.get("contrast") == CONTRAST.get(name)
        assert option.get("contrast") is None or option["contrast"] in colors
        assert option.get("shade") == (0.75 if name == "accent_hover" else None)
        assert option.get("type") == ("rule" if name == "header_rule" else None)
        assert option["default"] == "none" if name == "header_rule" else option["default"].startswith("#")
