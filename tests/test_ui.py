"""The shared kit and the phone app must look like one product: same token names, same values."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tokens(path):
    css = re.sub(r"/\*.*?\*/", "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)
    root = re.search(r":root\{(.*?)\}", css, re.S).group(1)
    return dict(re.findall(r"--([\w-]+)\s*:\s*([^;]+);", root))


def test_tokens_match_the_app():
    app, ui = tokens("app/app.css"), tokens("ui/tokens.css")
    own = {"tabbar"}
    assert {k: v for k, v in app.items() if k not in own} == {k: ui.get(k) for k in app if k not in own}


def test_there_is_no_green():
    for path in ("ui/tokens.css", "ui/kit.css"):
        for hexa in re.findall(r"#([0-9a-fA-F]{6})\b", (ROOT / path).read_text(encoding="utf-8")):
            r, g, b = (int(hexa[i:i + 2], 16) for i in (0, 2, 4))
            assert not (g > r + 25 and g > b + 25), f"#{hexa} in {path} is green"
