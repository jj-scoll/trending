import datetime as dt
from pathlib import Path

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


def test_snapshots_older_than_keep_window_are_pruned():
    dates = [TODAY - dt.timedelta(days=d) for d in (0, 1, 31, 32, 60)]
    assert t.snapshots_to_prune(dates, TODAY, keep=31) == [TODAY - dt.timedelta(days=32), TODAY - dt.timedelta(days=60)]
