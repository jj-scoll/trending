# trending

Daily GitHub trending repos per language, deeper than GitHub's 25 per language.

**Live page: https://jj-scoll.github.io/trending/**

A GitHub Action runs `trending.py` every morning (11:17 UTC). It:

1. Scrapes `github.com/trending/<lang>?since=daily|weekly|monthly` for 48 languages, plus the all-languages list (exact star gains).
2. Searches repos created in the last 30 days and since yesterday (every star on those is a gain).
3. Records the star count of every repo seen in the last 30 days in `data/snapshots/`, so later runs
   measure day, week and month gains for repos outside GitHub's top 25.

DuckDB, MCP, IaC (Terraform/OpenTofu/Terragrunt) and Nix repos in any language (their topic, new repos naming them,
and every repo in [awesome-duckdb](https://github.com/davidgasquez/awesome-duckdb)) are tagged and get a chip on the
board; the patterns are in `TAGS` in `trending.py`.
GitHub repos posted to Hacker News in the last 30 days with 10+ points (HN Algolia API) get an "HN 340 pts" badge and an "On Hacker News" filter.
The page marks repos that weren't listed on your last visit (kept in the browser's localStorage) and has a "New since last visit" filter.

It writes `data/latest.json` and `data/feed.xml` (RSS, top 30 by today's gain) and deploys `site/index.html` with them to GitHub Pages.

Keyword-stuffed bait repos (fake downloads, game and Roblox cheats, crypto sniper bots) are left out of
`latest.json` by `is_spam` in `trending.py`; the page shows how many were hidden.

```sh
python3 -I trending.py data          # one run, about 5 minutes
uv run --no-project --with pytest -- python -m pytest -q -o pythonpath=. tests
```

Languages are the `LANGS` dict in `trending.py`.
