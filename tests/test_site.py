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
# Tag every 7th row duckdb (11th mcp, 13th iac, 17th nix) and put every 5th on Hacker News,
# so each chip and the toggle have rows to show.
TAG_EVERY = {"duckdb": 7, "mcp": 11, "iac": 13, "nix": 17}
for i, r in enumerate(DATA["rows"]):
    r.pop("tags", None), r.pop("hn", None)
    tags = [t for t, n in TAG_EVERY.items() if i % n == 0]
    if tags:
        r["tags"] = tags
    if i % 5 == 0:
        r["hn"] = {"pts": 1000 + i, "id": 40000000 + i, "c": i % 50}


@pytest.fixture(scope="module")
def render(tmp_path_factory):
    site = tmp_path_factory.mktemp("site")
    shutil.copy(ROOT / "site" / "index.html", site)
    (site / "latest.json").write_text(json.dumps(DATA), encoding="utf-8")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def go(query="", profile=None):
        profile = profile or tmp_path_factory.mktemp("profile")
        out = subprocess.run(
            [BROWSER, "--headless=new", "--no-sandbox", "--disable-gpu", f"--user-data-dir={profile}",
             "--virtual-time-budget=8000", "--dump-dom", f"http://127.0.0.1:{srv.server_port}/{query}"],
            capture_output=True, text=True, timeout=60, check=True)
        return out.stdout

    go.site = site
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


def ranked(period, keep):
    return sorted((r for r in DATA["rows"] if r[period] and keep(r)), key=lambda r: -r[period][0])


def duck(r):
    return "duckdb" in r.get("tags", [])


def test_duckdb_chip_leads_the_board_with_its_top_repo_and_count(render):
    dom = render("?p=week")
    want = ranked("week", duck)
    chip = re.search(r'<div class="board" id="board">\s*<button class="tile tagtile"[^>]*data-tag="duckdb"[^>]*data-repo="([^"]*)"[^>]*>(.*?)</button>', dom, re.DOTALL)
    assert chip and html.unescape(chip.group(1)) == want[0]["repo"]
    assert re.search(r'DuckDB</span><span>' + str(len(want)) + '</span>', chip.group(2))


def test_duckdb_chip_in_the_url_filters_the_list_by_tag(render):
    dom = render("?p=week&lang=DuckDB")
    assert attrs(dom, "row") == [(r["lang"], r["repo"]) for r in ranked("week", duck)[:100]]
    assert re.search(r'class="tile tagtile"[^>]*data-tag="duckdb"[^>]*aria-pressed="true"', dom)
    assert "<h2 id=\"listtitle\">DuckDB this week</h2>" in dom


def test_hn_toggle_filters_rows_and_badges_link_the_story(render):
    dom = render("?p=month&hn=1")
    want = ranked("month", lambda r: r.get("hn"))
    assert attrs(dom, "row") == [(r["lang"], r["repo"]) for r in want[:100]]
    assert re.search(r'id="hn" aria-pressed="true"', dom)
    top = want[0]["hn"]
    assert (f'<a class="hn" href="https://news.ycombinator.com/item?id={top["id"]}" target="_blank" rel="noopener"'
            in dom.replace(' title="' + str(top["c"]) + ' comments on Hacker News"', ""))
    assert f'HN {top["pts"]:,} pts' in dom
    assert dom.count('class="hn"') == min(100, len(want))


def test_hn_toggle_combines_with_language_and_duckdb(render):
    assert attrs(render("?p=month&hn=1&lang=DuckDB"), "row") == [
        (r["lang"], r["repo"]) for r in ranked("month", lambda r: r.get("hn") and duck(r))[:100]]


def tagged(tag):
    return lambda r: tag in r.get("tags", [])


def test_tag_chips_lead_the_board_in_order(render):
    dom = render("?p=month")
    chips = re.findall(r'class="tile tagtile"[^>]*data-tag="([^"]*)"', dom)
    assert chips == ["duckdb", "mcp", "iac", "nix"]
    assert all(ranked("month", tagged(t)) for t in chips)


def test_mcp_chip_in_the_url_filters_the_list_by_tag(render):
    dom = render("?p=month&lang=MCP")
    assert attrs(dom, "row") == [(r["lang"], r["repo"]) for r in ranked("month", tagged("mcp"))[:100]]
    assert "<h2 id=\"listtitle\">MCP this month</h2>" in dom


def test_new_since_last_visit_marks_repos_the_last_visit_did_not_have(render, tmp_path):
    latest = render.site / "latest.json"
    old_rows = [r for i, r in enumerate(DATA["rows"]) if i % 3]
    old = {"meta": {**DATA["meta"], "generated": "2000-01-01"}, "rows": old_rows}
    profile = tmp_path / "profile"
    try:
        latest.write_text(json.dumps(old), encoding="utf-8")
        first = render("", profile)
        assert 'class="newmark"' not in first
        assert re.search(r'id="new"[^>]*hidden', first)
    finally:
        latest.write_text(json.dumps(DATA), encoding="utf-8")
    before = {r["repo"] for r in old_rows}
    want = ranked("month", lambda r: r["repo"] not in before)
    for _ in range(2):  # a reload on the same data day keeps the marks
        dom = render("?p=month&new=1", profile)
        assert attrs(dom, "row") == [(r["lang"], r["repo"]) for r in want[:100]]
        assert dom.count('class="newmark"') == min(100, len(want))
        assert re.search(r'id="new" aria-pressed="true"', dom)
