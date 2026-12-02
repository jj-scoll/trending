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
    # real repos from GitHub search, created 2026-09..11
    "em-dash repeat": ("Zotero — Zotero — Windows setup and configuration. Windows install walkthrough, configuration notes, and daily desktop use.",
                       ["configuration", "desktop-software", "windows-app", "zotero", "zotero-desktop"]),
    "phrase inside the lead": ("A Game About Digging A Hole Together A Game About Digging A Hole Trainer, A Game About Digging A Hole Trainer, A Game About Digging A Hole Together, A Game",
                               ["a-game-about", "a-game-about-digging-a-hole-togethe", "a-game-about-digging-a-hole-trainer", "a-game-about-trainer", "game"]),
    "pre-activated": ("Adobe Photoshop 2026 pre-activated build — offline installer, no account, archive password 2026. Full cracked software index.", []),
    "premium unlocked": ("The ultimate AI-powered video editing software. CapCut Pro — Full version with all premium features unlocked. Experience 4K HDR export, advanced AI tools and professional editing without limitations.", []),
    "standalone setup": ("Total Commander 10.53: Complete standalone setup with all features unlocked, ready to run on your desktop.",
                              ["commander", "file-tools", "how-to-install-total-commander", "productivity-utility", "total-commander"]),
    "Full Version title": ("Vtiger CRM Full Version: Business Management Suite for Windows",
                           ["business-management", "download-vtiger-crm", "small-medium-enterprises", "trial-version", "vtiger-crm"]),
    "year: superlative": ("Roblox Explorer Script Hub 2026: Ultimate Game Asset Browser & Lua Executor Guide", ["dex", "lua", "luau", "roblox"]),
    "free keyless": ("🌊 Wave Executor - free keyless Roblox script executor with a smooth workflow. Calm inject, ready-to-use hub, post-patch support. No clutter. Works on PC", []),
    "sniper workspace": ("Blackwave Crypto Sniper serves as a Windows cryptocurrency trading workspace with memecoin-focused configuration, RPC connection settings, DEX organization, trading parameters and application activity monitoring.", []),
    "template topics": ("Real-time hero intel and aim guidance built for Marvel Rivals matches.",
                        ["cmake", "configuration", "cpp", "directx-11", "directx-12"]),
    "stuffed aimbot topics": ("In-game guidance on tap—Vederin menus surface match intel and controls.",
                              ["apexleg-aim", "apexleg-aimbot", "apexleg-cheat", "apexleg-esp", "apexleg-hack"]),
    "complete-version topic": ("GCT Studio 2026: The Ultimate GCT File Manager and Deployment Tool for Windows 10 and 11",
                               ["complete", "complete-version", "download", "download-gct-loader-full-free-windows-11", "frp-bypass"]),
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
    # a list that names one item twice is not stuffing
    "repeat inside a list": ("The fastest, litest AI Gateway. Rust core with Python SDK. Call 100+ LLM APIs in OpenAI (or native) format with cost tracking, guardrails, load balancing, and logging [Bedrock, Azure, OpenAI, Anthropic, OpenAI, VertexAI, vLLM, Nvidia NIM]",
                             ["ai-gateway", "anthropic", "azure-openai", "bedrock", "gateway"]),
    "repeated ellipsis": ("🧑‍🏫 60+ Implementations/tutorials of deep learning papers with side-by-side notes 📝; including transformers (original, xl, switch, feedback, vit, ...), optimizers (adam, adabelief, sophia, ...), gans(cyclegan, stylegan2, ...), 🎮 reinforcement learning (ppo, dqn), capsnet, distillation, ... 🧠",
                          ["attention", "deep-learning", "deep-learning-tutorial", "gan", "literate-programming"]),
    "platform list": ("PC, Android, iOS and macOS port of the ICO (PS2) decompilation (nathanialf/ico): Windows, Linux, Steam Deck, Android, iPhone via LiveContainer and Apple-silicon Mac (contributed). Contains no game data.",
                      ["android", "decompilation", "ios", "linux", "macos"]),
    "c++ config library": ("A configuration library for C++.", ["cmake", "config", "configuration", "cpp", "cpp-17"]),
    "c++ config framework": ("Modern hierarchical C++ configuration framework (C++20 & C++17) inspired by Python's Hydra(https://hydra.cc/) and OmegaConf(https://omegaconf.readthedocs.io/). Fast, composable, with variable interpolation and reflection.",
                             ["cmake", "configuration", "cpp", "cpp17", "cpp20"]),
    "roblox studio agent": ("An open-source AI agent for Roblox Studio. Builds, scripts, and playtests in your place using your ChatGPT/Claude subscription or custom API.",
                            ["ai-agent", "blender", "electron", "luau", "mcp"]),
    "luau runtime": ("Luau runtime for running scripts outside Roblox Studio, with Roblox-shaped APIs, executor-compatible functions, sandboxing, native modules and local require support",
                     ["cli", "cpp", "developer-tools", "luau", "luau-runtime"]),
    "mev framework": ("A simple, modular, and fast framework for writing MEV bots in Rust.", []),
    "arbitrage searcher": ("A research-first quant bot for the terminal: Solana DEX arbitrage searcher with a Ratatui UI. Simulation-first, PAPER by default.",
                           ["arbitrage", "jito", "jupiter", "mev", "quant"]),
    "trainer client": ("Lightweight alternative Windows client for game trainers: hotkeys, overlay and phone control.",
                       ["game-trainer", "gpui", "hotkeys", "overlay", "rust"]),
    "full version in prose": ("A self-updating newspaper for old e-readers: the full version on a jailbroken Kindle 4, a browser version on most Kindles, Kobos, Boox and old tablets. One Docker container, no API keys.",
                              ["boox", "docker", "e-ink", "e-reader", "e-waste"]),
    "full version label": ("Open launcher UI for RayNeo iO smart glasses: pages, animations and the app SDK header. Full version: Spare io iPhone app. Non-commercial. Unofficial.", []),
    "pre-activated account": ("This is a script to automatically backup all mysql databases and user accounts on dreamhost to a pre-activated backups user backup account.", []),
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


def test_rekey_maps_refreshed_names_back_to_tracking_keys():
    # a renamed repo keeps its original key while its display name changes
    repos = {"old/name": {"repo": "New/Name"}, "a/b": {"repo": "a/b"}}
    live = {"new/name": {"stargazerCount": 5}, "a/b": {"stargazerCount": 7}}
    assert t.rekey(live, repos) == {"old/name": {"stargazerCount": 5}, "a/b": {"stargazerCount": 7}}


@pytest.mark.parametrize("url,want", [
    ("https://github.com/duckdb/duckdb", "duckdb/duckdb"),
    ("http://www.github.com/duckdb/duckdb/", "duckdb/duckdb"),
    ("https://github.com/duckdb/duckdb.git", "duckdb/duckdb"),
    ("https://github.com/duckdb/duckdb/tree/main/extension", "duckdb/duckdb"),
    ("https://github.com/a/b.c/blob/main/README.md#usage", "a/b.c"),
    ("https://github.com/a/b?tab=readme-ov-file", "a/b"),
    ("https://github.com/a/b#readme", "a/b"),
    ("https://GitHub.com/Owner/Repo", "Owner/Repo"),
])
def test_repo_from_url_reads_owner_and_repo(url, want):
    assert t.repo_from_url(url) == want


@pytest.mark.parametrize("url", [
    "https://gist.github.com/someone/abc123",
    "https://github.com/someone",
    "https://github.com/someone/",
    "https://github.com/",
    "https://github.com/orgs/duckdb/repositories",
    "https://github.com/features/copilot",
    "https://github.com/sponsors/someone",
    "https://github.com/topics/duckdb",
    "https://github.com/marketplace/actions/duckdb-setup",
    "https://github.com/settings/tokens",
    "https://github.com/apps/dependabot",
    "https://github.com/collections/machine-learning",
    "https://github.com/trending/rust",
    "https://github.com/about/careers",
    "https://github.com/pricing/plans",
    "https://github.com/enterprise/trial",
    "https://github.com/login/oauth",
    "https://github.com/site/terms",
    "https://github.com/security/advisories",
    "https://github.com/readme/stories",
    "https://github.com/users/someone/projects",
    "https://github.com/search/advanced",
    "https://github.com/notifications/beta",
    "https://github.com/explore/today",
    "https://github.com/events/universe",
    "https://notgithub.com/a/b",
    "https://example.com/?u=https://github.com/a/b",
    "https://github.com.evil.io/a/b",
    "https://github.com/a/b%22)%7Bx%7D",
    "ftp://github.com/a/b",
    "",
    None,
])
def test_repo_from_url_rejects_non_repo_links(url):
    assert t.repo_from_url(url) is None


def test_best_hn_story_per_repo_keeps_highest_points():
    hits = [
        {"objectID": "1", "url": "https://github.com/a/b", "points": 12, "num_comments": 3},
        {"objectID": "2", "url": "https://github.com/A/B/tree/main", "points": 340, "num_comments": 120},
        {"objectID": "3", "url": "https://github.com/a/b/issues/9", "points": 40, "num_comments": None},
        {"objectID": "4", "url": "https://github.com/c/d", "points": None, "num_comments": 0},
        {"objectID": "5", "url": "https://github.com/orgs/x", "points": 999, "num_comments": 1},
        {"objectID": "6", "url": None, "points": 50, "num_comments": 1},
    ]
    best = t.best_hn_stories(hits)
    assert {k.lower(): v for k, v in best.items()} == {
        "a/b": {"pts": 340, "id": 2, "c": 120},
    }


def test_hn_stories_under_ten_points_get_no_badge():
    hits = [
        {"objectID": "1", "url": "https://github.com/a/nine", "points": 9, "num_comments": 0},
        {"objectID": "2", "url": "https://github.com/a/ten", "points": 10, "num_comments": 0},
    ]
    assert list(t.best_hn_stories(hits)) == ["a/ten"]


@pytest.mark.parametrize("name,desc,topics", [
    ("duckdb/duckdb", "", []),
    ("someone/pg_DuckDB", "", []),
    ("a/b", "An extension for DuckDB.", []),
    ("a/b", "", ["sql", "duckdb-extension"]),
])
def test_duckdb_tag_from_name_description_or_topics(name, desc, topics):
    assert t.tags_for(name, desc, topics) == ["duckdb"]


def test_no_duckdb_mention_no_tag():
    assert t.tags_for("a/duck", "A duck database, not that one", ["duck", "db"]) == []
    assert t.tags_for("a/b", None, []) == []


@pytest.mark.parametrize("name,desc,topics,want", [
    ("a/github-mcp-server", "", [], ["mcp"]),
    ("a/b", "A Model Context Protocol server for Postgres", [], ["mcp"]),
    ("a/b", "", ["mcp-server", "llm"], ["mcp"]),
    ("a/terraform-provider-x", "", [], ["iac"]),
    ("a/b", "OpenTofu modules for AWS", [], ["iac"]),
    ("a/b", "", ["terragrunt"], ["iac"]),
    ("a/nixos-config", "", [], ["nix"]),
    ("a/b", "Reproducible dev shells with Nix flakes", [], ["nix"]),
    ("a/b", "", ["nixpkgs"], ["nix"]),
    ("a/b", "", ["nix-darwin"], ["nix"]),
    ("a/b", "DuckDB over MCP, deployed with Terraform on NixOS", [], ["duckdb", "iac", "mcp", "nix"]),
])
def test_topic_tags_from_name_description_or_topics(name, desc, topics, want):
    assert t.tags_for(name, desc, topics) == want


@pytest.mark.parametrize("name,desc,topics", [
    ("a/unix-tools", "Small tools for *nix and Unix systems", ["unix"]),
    ("a/phoenix", "Phoenix framework app", ["elixir"]),
    ("a/tofu-recipes", "Vegan tofu recipes", []),
    ("a/smcp", "", ["mcpe"]),
])
def test_lookalike_words_get_no_topic_tag(name, desc, topics):
    assert t.tags_for(name, desc, topics) == []


def feed_row(repo, day, desc="", hn=None):
    r = {"repo": repo, "lang": "Rust", "desc": desc, "stars": 100, "created": "2026-11-20", "topics": [],
         "day": day, "week": None, "month": [100, "new", None]}
    if hn:
        r["hn"] = hn
    return r


def test_feed_lists_top_day_gainers_as_rss_items():
    import xml.etree.ElementTree as ET
    rows = [feed_row("a/low", [5, "measured", None]), feed_row("a/none", None),
            feed_row("a/top", [90, "trending", 1], desc="Fast & <small>", hn={"pts": 120, "id": 7, "c": 3}),
            feed_row("a/mid", [40, "new", None])]
    rss = ET.fromstring(t.feed_xml(rows, "2026-12-02", top=2))
    assert rss.tag == "rss" and rss.get("version") == "2.0"
    ch = rss.find("channel")
    assert ch.findtext("link") == t.SITE
    items = ch.findall("item")
    assert [i.findtext("guid") for i in items] == ["https://github.com/a/top", "https://github.com/a/mid"]
    top = items[0]
    assert top.findtext("link") == "https://github.com/a/top"
    assert top.findtext("title") == "a/top: +90 stars today (Rust)"
    assert "Fast & <small>" in top.findtext("description") and "Hacker News: 120 points" in top.findtext("description")
    assert top.findtext("pubDate") == "Wed, 02 Dec 2026 00:00:00 +0000"


def test_repos_in_markdown_finds_each_repo_link_once():
    md = """# Awesome DuckDB [![Awesome](https://awesome.re/badge.svg)](https://awesome.re)
- [DuckDB](https://github.com/duckdb/duckdb) - the database.
- [Again](https://github.com/duckdb/duckdb/) - same repo, trailing slash.
- [DuckDB.NET](https://github.com/Giorgi/DuckDB.NET/) - .NET bindings.
- [Splink](http://github.com/moj-analytical-services/splink) - record linkage.
- [Kuzu ext](https://github.com/kuzudb/kuzu/tree/master/extension/duckdb), <https://github.com/x/y>
- [Setup action](https://github.com/marketplace/actions/duckdb-setup)
- [Profile](https://github.com/davidgasquez) and [gist](https://gist.github.com/u/abc)
- [Docs](https://duckdb.org/docs)
"""
    assert t.repos_in_markdown(md) == ["duckdb/duckdb", "Giorgi/DuckDB.NET", "moj-analytical-services/splink",
                                       "kuzudb/kuzu", "x/y"]
