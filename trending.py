"""Daily GitHub trending by language.

Each run, per language:
  - scrape github.com/trending/<slug>?since=daily|weekly|monthly  (exact gains, top ~25)
  - search repos created in the last 30 days and the last day       (new repos: all stars are gains)
Plus DuckDB, MCP, IaC and Nix repos in any language (topic/name search, and the awesome-duckdb list; see TAGS)
and GitHub repos posted to Hacker News in the last 30 days (best story kept as "hn").
Then snapshot the star count of every repo seen in the last 30 days, so later runs can
measure day/week/month gains for repos GitHub's top 25 leaves out.

Usage: python3 -I trending.py <datadir>
Writes <datadir>/latest.json (the page's data), feed.xml (RSS), repos.json and snapshots/YYYY-MM-DD.csv.
"""
import csv
import datetime as dt
import html
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

# display name -> (search qualifier, trending slug)
LANGS = {
    "Python": ("python", "python"), "TypeScript": ("typescript", "typescript"),
    "JavaScript": ("javascript", "javascript"), "Rust": ("rust", "rust"), "Go": ("go", "go"),
    "Zig": ("zig", "zig"), "C": ("c", "c"), "C++": ("cpp", "c++"), "C#": ("csharp", "c%23"),
    "Java": ("java", "java"), "Kotlin": ("kotlin", "kotlin"), "Swift": ("swift", "swift"),
    "Dart": ("dart", "dart"), "Ruby": ("ruby", "ruby"), "PHP": ("php", "php"),
    "Elixir": ("elixir", "elixir"), "Gleam": ("gleam", "gleam"), "Haskell": ("haskell", "haskell"),
    "OCaml": ("ocaml", "ocaml"), "Lua": ("lua", "lua"), "Scala": ("scala", "scala"),
    "Julia": ("julia", "julia"), "Nix": ("nix", "nix"), "HCL": ("hcl", "hcl"),
    "Shell": ("shell", "shell"), "Jupyter Notebook": ("jupyter-notebook", "jupyter-notebook"),
    "Svelte": ("svelte", "svelte"), "Vue": ("vue", "vue"),
    "HTML": ("html", "html"), "CSS": ("css", "css"), "Markdown": ("markdown", "markdown"),
    "Objective-C": ("objective-c", "objective-c"), "R": ("r", "r"), "Perl": ("perl", "perl"),
    "PowerShell": ("powershell", "powershell"), "Clojure": ("clojure", "clojure"),
    "Erlang": ("erlang", "erlang"), "F#": ("fsharp", "f%23"), "Vim Script": ("vim-script", "vim-script"),
    "Emacs Lisp": ("emacs-lisp", "emacs-lisp"), "Nim": ("nim", "nim"), "Crystal": ("crystal", "crystal"),
    "Odin": ("odin", "odin"), "Solidity": ("solidity", "solidity"), "Assembly": ("assembly", "assembly"),
    "Dockerfile": ("dockerfile", "dockerfile"), "Astro": ("astro", "astro"), "Mojo": ("mojo", "mojo"),
}
PERIODS = {"day": ("daily", 1), "week": ("weekly", 7), "month": ("monthly", 30)}
KEEP_DAYS = 31
HN_MIN_POINTS = 10  # below this most HN posts are self-promotion nobody upvoted
SITE = "https://jj-scoll.github.io/trending/"
# tag -> (pattern over lowercased name, description and topics; GitHub topic and word searched for it daily)
TAGS = {
    "duckdb": (r"duckdb", "duckdb"),
    "mcp": (r"\bmcp\b|model[ -]context[ -]protocol", "mcp"),
    "iac": (r"terraform|opentofu|terragrunt", "terraform"),
    "nix": (r"(?<![\w*])nix(os|pkgs)?\b", "nix"),
}
AWESOME_DUCKDB ="https://raw.githubusercontent.com/davidgasquez/awesome-duckdb/main/README.md"

ROW = re.compile(r'<article class="Box-row">(.*?)</article>', re.DOTALL)
HREF = re.compile(r'<h2 class="h3 lh-condensed">\s*<a[^>]*href="/([^"/]+/[^"/]+)"', re.DOTALL)
DESC = re.compile(r'<p class="col-9[^"]*">(.*?)</p>', re.DOTALL)
TOTAL = re.compile(r'href="/[^"]+/stargazers"[^>]*>.*?</svg>\s*([\d,]+)', re.DOTALL)
GAIN = re.compile(r"([\d,]+) stars (?:today|this week|this month)")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
GH_URL = re.compile(r"(?i:https?://(?:www\.)?github\.com)/([^/?#]+)/([^/?#]+)")
GH_LINK = re.compile(r"(?i:https?://(?:www\.)?github\.com)/[^\s)\]>\"'<]+")
GH_RESERVED = {"orgs", "features", "sponsors", "topics", "marketplace", "settings", "apps", "collections", "trending",
               "about", "pricing", "enterprise", "login", "site", "security", "readme", "users", "search",
               "notifications", "explore", "events"}

SPAM_BAIT = re.compile(r"download free|windows x64 portable|portable studio|keyless luau|auto ?farm|\baimbot\b|free keyless"
                       r"|pre-?activated (build|desktop|offline)|[,—] pre-?activated|premium features unlocked|complete standalone setup"
                       r"|(memecoin|cryptocurrency) trading workspace|\b20\d\d: (the )?(best|ultimate|fastest|advanced)\b"
                       r"|(?-i:\bFull[- ]Version\b)", re.IGNORECASE)
SPAM_TOPICS = {"cheat", "cheats", "aimbot", "autofarm", "keyless", "wallhack", "mod-menu", "external-cheat",
               "roblox-script", "roblox-scripts", "luau-executor", "roblox-executor", "sniper-bot", "mev-bot", "crypto-bot",
               "complete-version", "full-installer", "massgravel"}
SPAM_SUFFIX = re.compile(r"-(20\d\d|download|download-pc|portable|keyless|autofarm|pastebin|free|full|installer|github|roblox"
                         r"|aimbot|mod-menu)$")
SPAM_TEMPLATE = {"cmake", "configuration", "cpp", "directx-11"}  # one batch of cheat/bot repos, 2026-11-27


def num(s):
    return int(s.replace(",", ""))


def valid_repo(name):
    return bool(REPO.match(name))


def parse_trending(page):
    """Rows of a github.com/trending page, in rank order."""
    rows = []
    for block in ROW.findall(page):
        h, g = HREF.search(block), GAIN.search(block)
        if not h or not g or not valid_repo(h.group(1)):
            continue
        d, t = DESC.search(block), TOTAL.search(block)
        rows.append({
            "repo": h.group(1),
            "desc": html.unescape(re.sub(r"<[^>]+>", "", d.group(1))).strip() if d else "",
            "stars": num(t.group(1)) if t else None,
            "gain": num(g.group(1)),
            "rank": len(rows) + 1,
        })
    return rows


def period_gain(period, today, stars, created, hit, snaps):
    """(gain, how, rank) for one repo and period, or None if nothing measures it.

    how: "trending" = GitHub's own count, "new" = repo created inside the window so every
    star counts, "measured" = today's stars minus the snapshot from exactly one period ago.
    """
    days = PERIODS[period][1]
    if hit:
        return hit["gain"], "trending", hit["rank"]
    if created and created >= today - dt.timedelta(days=days):
        return stars, "new", None
    past = snaps.get(today - dt.timedelta(days=days))
    if past is not None:
        return stars - past, "measured", None
    return None


def add_hit(hits, key, gain, rank, overall):
    """Record a trending hit. The all-languages list never overrides a language page's hit,
    and its rank (position among all languages) is dropped as it isn't comparable."""
    if key not in hits:
        hits[key] = {"gain": gain, "rank": None if overall else rank}


def resolve_lang(page_lang, primary):
    return page_lang or primary or "Other"


def is_spam(desc, topics):
    """Keyword-stuffed bait repos: fake downloads, game and Roblox cheats, crypto sniper bots.

    Tuned on the 2026-12-01 page plus GitHub search results for repos created 2026-09..11; no rule hit
    a repo on a GitHub trending list or a well-known project in that sample.
    """
    phrases = [p.strip().lower() for p in re.split(r"[,—]", desc) if p.strip()]
    if len(phrases) >= 3 and (phrases[0] in phrases[1:]  # "X, X Windows, X, X" / "X — X — Windows setup"
                              # "X, X Bot, X Sniper" / "X Y, Y, X, ..."
                              or sum(p.startswith(phrases[0]) or (len(p) >= 12 and p in phrases[0])
                                     for p in phrases[1:]) >= 2):
        return True
    if SPAM_BAIT.search(desc) or SPAM_TOPICS & set(topics) or SPAM_TEMPLATE <= set(topics):
        return True
    # stuffed topics: three or more on one stem, padded with -2026, -download, -portable...
    stems = Counter(x.split("-")[0] for x in topics)
    return bool(stems) and stems.most_common(1)[0][1] >= 3 and any(SPAM_SUFFIX.search(x) for x in topics)


def repo_from_url(url):
    """owner/repo of a github.com link (any path below the repo), or None for anything else:
    gists, profile pages, and GitHub's own pages such as /orgs, /topics or /marketplace."""
    m = GH_URL.match(url or "")
    if not m or m.group(1).lower() in GH_RESERVED:
        return None
    name = m.group(1) + "/" + re.sub(r"\.git$", "", m.group(2))
    return name if valid_repo(name) else None


def repos_in_markdown(text):
    """Each repo linked from a markdown page, once, in order of first link."""
    out = {}
    for url in GH_LINK.findall(text):
        name = repo_from_url(url)
        if name:
            out.setdefault(name.lower(), name)
    return list(out.values())


def best_hn_stories(hits):
    """repo -> its highest-points HN story {"pts", "id", "c"} from Algolia hits."""
    best = {}
    for h in hits:
        name = repo_from_url(h.get("url"))
        if not name:
            continue
        story = {"pts": h.get("points") or 0, "id": int(h["objectID"]), "c": h.get("num_comments") or 0}
        if story["pts"] < HN_MIN_POINTS:
            continue
        if name.lower() not in best or story["pts"] > best[name.lower()][1]["pts"]:
            best[name.lower()] = (name, story)
    return dict(best.values())


def tags_for(name, desc, topics):
    text = " ".join([name, desc or "", *topics]).lower()
    return sorted(tag for tag, (pat, _) in TAGS.items() if re.search(pat, text))


def feed_xml(rows, generated, top=30):
    """RSS 2.0 of the top day gainers. guid is the repo URL, so a feed reader shows each repo once."""
    e = html.escape
    when = dt.datetime.combine(dt.date.fromisoformat(generated), dt.time(), dt.UTC).strftime("%a, %d %b %Y %H:%M:%S +0000")
    items = []
    for r in sorted((r for r in rows if r["day"]), key=lambda r: -r["day"][0])[:top]:
        link = "https://github.com/" + r["repo"]
        desc = r["desc"] + (f" (Hacker News: {r['hn']['pts']} points)" if r.get("hn") else "")
        items.append(f"<item><title>{e(r['repo'])}: +{r['day'][0]:,} stars today ({e(r['lang'] or 'Other')})</title>"
                     f"<link>{link}</link><guid>{link}</guid><description>{e(desc)}</description>"
                     f"<pubDate>{when}</pubDate></item>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel><title>Trending by language</title>'
            f"<link>{SITE}</link><description>GitHub repos gaining the most stars today</description>"
            f"<lastBuildDate>{when}</lastBuildDate>{''.join(items)}</channel></rss>\n")


def snapshots_to_prune(dates, today, keep=KEEP_DAYS):
    return sorted((d for d in dates if d < today - dt.timedelta(days=keep)), reverse=True)


# ---------------------------------------------------------------- network


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def fetch_trending(slug, since):
    r = subprocess.run(["curl", "-sS", "-f", "--retry", "3", "-A", "Mozilla/5.0",
                        f"https://github.com/trending{'/' + slug if slug else ''}?since={since}"],
                       capture_output=True, text=True)
    if r.returncode:
        log(f"trending {slug} {since}: curl exit {r.returncode}")
        return []
    return parse_trending(r.stdout)


def search(q, per_page):
    r = subprocess.run(["gh", "api", "-X", "GET", "search/repositories", "-f", f"q={q}",
                        "-f", "sort=stars", "-f", "order=desc", "-f", f"per_page={per_page}"],
                       capture_output=True, text=True)
    time.sleep(2.2)  # search API allows 30 requests a minute
    if r.returncode:
        log(f"search {q!r}: {r.stderr.strip()}")
        return []
    return json.loads(r.stdout)["items"]


def curl_json(url, *params):
    r = subprocess.run(["curl", "-sS", "-f", "--retry", "3", "-G", url, *(a for p in params for a in ("--data-urlencode", p))],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"curl exit {r.returncode}: {r.stderr.strip()[:200]}")
    return json.loads(r.stdout)


def hn_github_stories(start, end):
    """HN stories linking to github.com posted in [start, end) (unix seconds). Algolia returns
    at most 1000 hits per query however many pages it reports, so busy windows are halved."""
    q = ("https://hn.algolia.com/api/v1/search_by_date", "tags=story", "query=github.com",
         "restrictSearchableAttributes=url", f"numericFilters=created_at_i>={start},created_at_i<{end}",
         "hitsPerPage=1000")
    d = curl_json(*q, "page=0")
    if d["nbHits"] > 1000 and end - start > 3600:
        mid = (start + end) // 2
        return hn_github_stories(start, mid) + hn_github_stories(mid, end)
    hits = d["hits"]
    for page in range(1, d["nbPages"]):
        hits += curl_json(*q, f"page={page}")["hits"]
    return hits


def rekey(live, repos):
    """refresh() keys results by each repo's current display name; map them back to the
    tracking key, which differs once a repo has been renamed."""
    by_name = {v["repo"].lower(): k for k, v in repos.items()}
    return {by_name[n]: info for n, info in live.items() if n in by_name}


def refresh(names):
    """Current stars/created/description for repo names, 50 per GraphQL request."""
    out = {}
    for i in range(0, len(names), 50):
        chunk = names[i:i + 50]
        fields = "nameWithOwner stargazerCount createdAt description primaryLanguage { name }"
        body = " ".join(
            f'r{j}: repository(owner: "{n.split("/")[0]}", name: "{n.split("/")[1]}") {{ {fields} }}'
            for j, n in enumerate(chunk))
        r = subprocess.run(["gh", "api", "graphql", "--input", "-"], input=json.dumps({"query": "{" + body + "}"}),
                           capture_output=True, text=True)
        try:
            data = json.loads(r.stdout).get("data") or {}
        except json.JSONDecodeError:
            log(f"graphql chunk {i}: {r.stderr.strip()[:200]}")
            continue
        for j, n in enumerate(chunk):
            if data.get(f"r{j}"):
                out[n.lower()] = data[f"r{j}"]
    return out


# ---------------------------------------------------------------- run


def main(datadir):
    root = Path(datadir)
    snapdir = root / "snapshots"
    snapdir.mkdir(parents=True, exist_ok=True)
    today = dt.datetime.now(dt.UTC).date()
    repos_path = root / "repos.json"
    repos = json.loads(repos_path.read_text()) if repos_path.exists() else {}

    def tag(rec, tags):
        if set(tags) - set(rec.get("tags", [])):
            rec["tags"] = sorted(set(rec.get("tags", [])) | set(tags))

    def seen(name, lang, topics=(), tags=(), **kw):
        rec = repos.setdefault(name.lower(), {"repo": name, "lang": lang, "desc": "", "created": None, "topics": []})
        rec["last_seen"] = str(today)
        if lang and not rec["lang"]:
            rec["lang"] = lang
        for k, v in kw.items():
            if v:
                rec[k] = v
        if topics:
            rec["topics"] = list(topics)[:5]
        tag(rec, [*tags, *tags_for(name, rec["desc"], topics)])  # all topics, not just the 5 kept
        return rec

    hits = {p: {} for p in PERIODS}
    for lang, (q, slug) in LANGS.items():
        for period, (since, _) in PERIODS.items():
            for row in fetch_trending(slug, since):
                add_hit(hits[period], row["repo"].lower(), row["gain"], row["rank"], overall=False)
                seen(row["repo"], lang, desc=row["desc"])
            time.sleep(0.5)
        for window, floor, per_page in ((30, 10, 100), (1, 3, 50)):
            since = today - dt.timedelta(days=window)
            for it in search(f"language:{q} created:>={since} stars:>={floor}", per_page):
                if valid_repo(it["full_name"]):
                    seen(it["full_name"], lang, desc=(it["description"] or "").strip(),
                         created=it["created_at"][:10], topics=it.get("topics", []))
        log(f"{lang:18} tracked={len(repos)}")

    # all-languages lists catch untracked languages and repos with no language at all
    for period, (since, _) in PERIODS.items():
        for row in fetch_trending("", since):
            add_hit(hits[period], row["repo"].lower(), row["gain"], row["rank"], overall=True)
            seen(row["repo"], None, desc=row["desc"])

    # Tagged repos (DuckDB, MCP, IaC, Nix) in any language; their language comes from GitHub (primaryLanguage) below
    month_ago = today - dt.timedelta(days=30)
    for _, word in TAGS.values():
        for q in (f"topic:{word} pushed:>={month_ago}", f"{word} in:name,description created:>={month_ago} stars:>=3"):
            for it in search(q, 100):
                if valid_repo(it["full_name"]):
                    seen(it["full_name"], None, desc=(it["description"] or "").strip(),
                         created=it["created_at"][:10], topics=it.get("topics", []))
    r = subprocess.run(["curl", "-sS", "-f", "--retry", "3", AWESOME_DUCKDB], capture_output=True, text=True)
    listed = repos_in_markdown(r.stdout) if not r.returncode else []
    for name in listed:
        seen(name, None, tags=["duckdb"])
    log(f"awesome-duckdb: {len(listed)} repos" + (f" (curl exit {r.returncode})" if r.returncode else ""))

    # GitHub repos posted to Hacker News in the last 30 days, best story each
    now = int(time.time())
    try:
        stories = best_hn_stories(hn_github_stories(now - 30 * 86400, now + 1))
    except (RuntimeError, json.JSONDecodeError, KeyError) as e:
        log(f"hacker news: {e}")
        stories = {}
    for name, story in stories.items():
        rec = seen(name, None)
        if story["id"] == rec.get("hn", {}).get("id") or story["pts"] >= rec.get("hn", {}).get("pts", -1):
            rec["hn"] = story
    log(f"hacker news: {len(stories)} repos, tracked={len(repos)}")

    cutoff = str(today - dt.timedelta(days=30))
    repos = {k: v for k, v in repos.items() if v["last_seen"] >= cutoff}

    live = rekey(refresh([v["repo"] for v in repos.values()]), repos)
    with open(snapdir / f"{today}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["repo", "stars"])
        for k, info in sorted(live.items()):
            w.writerow([k, info["stargazerCount"]])
            rec = repos[k]
            rec["created"] = info["createdAt"][:10]
            rec["repo"] = info["nameWithOwner"]
            rec["lang"] = resolve_lang(rec["lang"], (info.get("primaryLanguage") or {}).get("name"))
            rec["desc"] = rec["desc"] or (info["description"] or "").strip()
            tag(rec, tags_for(rec["repo"], rec["desc"] + " " + (info["description"] or ""), rec["topics"]))

    snaps = {}
    for p in snapdir.glob("*.csv"):
        d = dt.date.fromisoformat(p.stem)
        if d < today:
            with open(p, newline="") as f:
                snaps[d] = {r["repo"]: int(r["stars"]) for r in csv.DictReader(f)}

    rows, spam = [], 0
    for k, info in live.items():
        rec = repos[k]
        stars = info["stargazerCount"]
        created = dt.date.fromisoformat(rec["created"]) if rec["created"] else None
        mine = {d: s[k] for d, s in snaps.items() if k in s}
        gains = {p: period_gain(p, today, stars, created, hits[p].get(k), mine) for p in PERIODS}
        if any(gains.values()) and is_spam(rec["desc"], rec["topics"]):
            spam += 1
        elif any(gains.values()):
            rows.append({"repo": rec["repo"], "lang": rec["lang"], "desc": rec["desc"], "stars": stars,
                         "created": rec["created"], "topics": rec["topics"], **gains,
                         **{k: rec[k] for k in ("tags", "hn") if rec.get(k)}})

    for d in snapshots_to_prune(list(snaps), today):
        (snapdir / f"{d}.csv").unlink()

    repos_path.write_text(json.dumps(repos, ensure_ascii=False, indent=0, sort_keys=True))
    meta = {"generated": str(today), "rows": len(rows), "tracked": len(live), "spam_hidden": spam,
            "snapshot_days": len(snaps) + 1, "languages": list(LANGS)}
    (root / "latest.json").write_text(json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, separators=(",", ":")))
    (root / "feed.xml").write_text(feed_xml(rows, str(today)), encoding="utf-8")
    log(meta)


if __name__ == "__main__":
    main(sys.argv[1])
