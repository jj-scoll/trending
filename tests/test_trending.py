import datetime as dt
from pathlib import Path

import pytest

import trending as t

FIX = Path(__file__).parent / "fixtures" / "trending_rust_daily.html"
TODAY = dt.date(2026, 12, 1)


def test_parse_trending_reads_rows_in_rank_order():
    rows = t.parse_trending(FIX.read_text(encoding="utf-8"))
    assert [(r["repo"], r["gain"], r["stars"], r["rank"]) for r in rows] == [
        ("janhq/jan", 20, 46322, 1),
        ("oxc-project/tsrs", 16, 3508, 2),
        ("malisper/pgrust", 21, 6348, 3),
    ]
    assert rows[0]["desc"].startswith("Jan is an open source alternative to ChatGPT")


def test_parse_trending_handles_week_and_month_wording():
    html = FIX.read_text(encoding="utf-8")
    assert [r["gain"] for r in t.parse_trending(html.replace("stars today", "stars this month"))] == [20, 16, 21]
    assert [r["gain"] for r in t.parse_trending(html.replace("stars today", "stars this week"))] == [20, 16, 21]


def test_valid_repo_rejects_anything_unsafe_for_a_graphql_string():
    assert t.valid_repo("oxc-project/tsrs")
    assert t.valid_repo("a.b_c/d-e.f")
    assert not t.valid_repo('a/b"){x}')
    assert not t.valid_repo("a/b/c")
    assert not t.valid_repo("a")


def test_trending_hit_wins_over_everything():
    hit = {"gain": 20, "rank": 1}
    snaps = {TODAY - dt.timedelta(days=1): 10}
    assert t.period_gain("day", TODAY, 500, TODAY, hit, snaps) == (20, "trending", 1)


def test_repo_created_inside_window_counts_all_its_stars():
    created = TODAY - dt.timedelta(days=3)
    assert t.period_gain("week", TODAY, 500, created, None, {}) == (500, "new", None)
    assert t.period_gain("day", TODAY, 500, created, None, {}) is None


def test_measured_gain_uses_snapshot_exactly_one_period_back():
    created = TODAY - dt.timedelta(days=90)
    snaps = {TODAY - dt.timedelta(days=1): 100, TODAY - dt.timedelta(days=7): 40}
    assert t.period_gain("day", TODAY, 130, created, None, snaps) == (30, "measured", None)
    assert t.period_gain("week", TODAY, 130, created, None, snaps) == (90, "measured", None)
    assert t.period_gain("month", TODAY, 130, created, None, snaps) is None


def test_no_source_means_no_gain():
    assert t.period_gain("day", TODAY, 130, TODAY - dt.timedelta(days=90), None, {}) is None
    assert t.period_gain("day", TODAY, 130, None, None, {}) is None


def test_overall_trending_never_overwrites_a_language_page_hit():
    hits = {}
    t.add_hit(hits, "a/b", 50, 3, overall=False)
    t.add_hit(hits, "a/b", 50, 9, overall=True)
    t.add_hit(hits, "c/d", 70, 1, overall=True)
    assert hits == {"a/b": {"gain": 50, "rank": 3}, "c/d": {"gain": 70, "rank": None}}


def test_lang_comes_from_the_trending_page_else_github_else_other():
    assert t.resolve_lang("Rust", "C") == "Rust"
    assert t.resolve_lang(None, "Markdown") == "Markdown"
    assert t.resolve_lang(None, None) == "Other"


SPAM = {  # real repos from the 2026-12-01 run, one per family of spam
    "repeated phrase": ("Pro Tools Audio, Pro Tools Audio Windows, Pro Tools Audio, Pro Tools",
                        ["pro", "pro-tools", "pro-tools-2026", "pro-tools-audio", "pro-tools-audio-suite"]),
    "echoed phrase": ("GMGN Sniper Bot, GMGN Sniper Bot Trading Bot, GMGN Sniper Bot Sniper Bot Copy Trade MEV CLI, Gmgn Sniper Bot Mev Open Source", []),
    "download bait": ("pkg-config-lite Pro Portable Setup Studio, pkg-config-lite Download Free Windows x64", []),
    "auto farm": ("Brookhaven Rp Auto Farm Macro Pc Autofarm Script", []),
    "aimbot in prose": ("VOXI launcher - utility menu   Aimbot / ESP / Radar free", []),
    "cheat topic": ("Valorant External", ["cheat", "comfyui", "cuda", "download", "external"]),
    "crypto bot topic": ("Trading", ["bot", "bundler", "cli", "copy-trading", "crypto-bot"]),
    "stuffed topics": ("Atlas VPN Premium for Windows 10/11. Encrypts your internet traffic.",
                       ["atlas", "atlas-vpn", "atlas-vpn-free", "atlas-vpn-installer", "atlas-vpn-premium"]),
}
REAL = {
    "hack in prose": ("Honeypots that hack the hacking agent back", []),
    "game source": ("The full source code for Portal 2, including some leftovers from Half-Life 2: Episode Three.",
                    ["half-life", "half-life-2", "portal-2", "portal2", "steam"]),
    "security tool": ("A Claude Code skill bundle for bug hunting and external red-team work - 85 skills, 16 slash commands", []),
    "crypto project": ("Open-source market event engine. Solana, Robinhood Chain, and file imports become one record.",
                       ["blockchain", "cli", "cryptocurrency", "defi", "ethereum"]),
    "rust executor": ("A small async executor, built on io_uring", ["async", "executor", "rust"]),
    "advent of code": ("My solutions", ["advent-of-code", "advent-of-code-2026", "aoc", "rust"]),
    "esp32 and trainers": ("Firmware", ["esp", "esp32", "embedded", "trainer"]),
    "react family": ("Hooks, components, and utilities", ["react", "react-native", "react-hooks", "react-components"]),
    "plain list": ("Fast, small, safe, and portable", []),
    "empty": ("", []),
}


@pytest.mark.parametrize("kind", SPAM)
def test_is_spam_catches_each_family(kind):
    assert t.is_spam(*SPAM[kind])


@pytest.mark.parametrize("kind", REAL)
def test_is_spam_leaves_real_projects(kind):
    assert not t.is_spam(*REAL[kind])


def test_snapshots_older_than_keep_window_are_pruned():
    dates = [TODAY - dt.timedelta(days=d) for d in (0, 1, 31, 32, 60)]
    assert t.snapshots_to_prune(dates, TODAY, keep=31) == [TODAY - dt.timedelta(days=32), TODAY - dt.timedelta(days=60)]
