"""Render site/index.html in headless Chromium against data/latest.json and check the DOM."""
import functools
import html
import http.server
import json
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
BROWSER = next(filter(None, map(shutil.which, ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable"])), None)
pytestmark = pytest.mark.skipif(not BROWSER, reason="no Chromium or Chrome on PATH")
DATA = json.loads((ROOT / "data" / "latest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def render(tmp_path_factory):
    site = tmp_path_factory.mktemp("site")
    shutil.copy(ROOT / "site" / "index.html", site)
    shutil.copy(ROOT / "data" / "latest.json", site)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def go(query=""):
        profile = tmp_path_factory.mktemp("profile")
        out = subprocess.run(
            [BROWSER, "--headless=new", "--no-sandbox", "--disable-gpu", f"--user-data-dir={profile}",
             "--virtual-time-budget=8000", "--dump-dom", f"http://127.0.0.1:{srv.server_port}/{query}"],
            capture_output=True, text=True, timeout=60, check=True)
        return out.stdout

    yield go
    srv.shutdown()


def attrs(dom, cls):
    """(data-lang, data-repo) of every element whose class list starts with `cls`."""
    pat = re.compile(r'<\w+ class="' + cls + r'\b[^"]*"[^>]*?data-lang="([^"]*)"[^>]*?data-repo="([^"]*)"')
    return [(html.unescape(a), html.unescape(b)) for a, b in pat.findall(dom)]


def top_per_lang(period):
    best = {}
    for r in DATA["rows"]:
        if r[period] and (r["lang"] not in best or r[period][0] > best[r["lang"]][period][0]):
            best[r["lang"]] = r
    langs = sorted(best, key=lambda l: (l == "Other", -best[l][period][0]))
    return [(l, best[l]["repo"]) for l in langs]


def test_board_shows_the_top_repo_of_each_language_today(render):
    assert attrs(render(), "tile") == top_per_lang("day")


def test_board_follows_the_period_in_the_url(render):
    assert attrs(render("?p=month"), "tile") == top_per_lang("month")


def test_lang_in_the_url_filters_the_list_and_sorts_by_period_gain(render):
    dom = render("?p=week&lang=Rust")
    rows = attrs(dom, "row")
    want = sorted((r for r in DATA["rows"] if r["week"] and r["lang"] == "Rust"), key=lambda r: -r["week"][0])
    assert rows == [("Rust", r["repo"]) for r in want[:100]]
    assert re.search(r'class="tile[^"]*"[^>]*data-lang="Rust"[^>]*aria-pressed="true"', dom)
