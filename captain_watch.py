# Watch new posts by some Fugle blog authors (艦長 J, 交易書生, ...).
# - Saves the post list to docs/captain.json
# - Builds a simple web page docs/captain.html (for GitHub Pages)
# - Sends a Telegram message when a new post appears (only if secrets are set)
# Uses only the Python standard library.
# TOKEN and CHAT_ID come from GitHub Secrets. Never write them in this file.

import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# ---- Settings ----
SITE = "https://blog.fugle.tw"
# Add more authors here. "keyword": keep only posts that have this word ("" = keep all)
AUTHORS = [
    {"name": "艦長 J", "url": SITE + "/author/jonah-cheng", "keyword": "艦長"},
    {"name": "交易書生", "url": SITE + "/author/k-trading", "keyword": ""},
    {"name": "麥米", "url": SITE + "/author/mymi", "keyword": ""},
]
MAX_KEEP = 40             # posts to keep per author
EXCERPT_LEN = 80          # short excerpt only (respect the author's copyright)
OUT_JSON = "docs/captain.json"
OUT_HTML = "docs/captain.html"

TOKEN = os.environ.get("TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
TW = timezone(timedelta(hours=8))
DISCLAIMER = re.compile(r"本專欄由作者.*?千萬不要被我影響。\s*(＊＊＊)?", re.S)
DATE_RE = re.compile(r"(20\d\d)\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})")


def get_text(url):
    """Download a page as text. Try 3 times."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:
            print(f"Fetch failed ({i + 1}/3): {e}")
            time.sleep(5)
    return ""


def clean(s):
    """Remove HTML tags and extra spaces."""
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def fmt_date(m):
    y, mo, d = m.groups()
    return f"{y}-{int(mo):02d}-{int(d):02d}"


def find_date(url, texts, nearby):
    """Post date: from the link, then the card text, then text near the link."""
    m = re.search(r"(20\d\d)-(\d\d)-(\d\d)", url)
    if m:
        return "-".join(m.groups())
    # The site shows the post date like 2026.11.13 next to the author name
    m = re.search(r"(20\d\d)\.(\d\d)\.(\d\d)", " ".join(texts) + " " + nearby)
    if m:
        return fmt_date(m)
    for t in texts + [nearby]:
        m = DATE_RE.search(t)
        if m:
            return fmt_date(m)
    return ""


def parse_posts(page, keyword):
    """Find post links, titles, dates and a short excerpt on an author page."""
    found = {}  # url -> {"texts": [...], "alts": [...], "nearby": str}
    # Each post link looks like href="/post/xxxx"; one post can have many links
    for m in re.finditer(r'href="(/post/[^"#?]+)"[^>]*>(.*?)</a>', page, re.S):
        url = SITE + m.group(1)
        raw = m.group(2)
        item = found.setdefault(url, {"texts": [], "alts": [], "nearby": ""})
        item["alts"] += [html.unescape(a) for a in re.findall(r'alt="([^"]+)"', raw)]
        text = clean(raw)
        if text:
            item["texts"].append(text)
        if not item["nearby"]:
            item["nearby"] = clean(page[m.end(): m.end() + 1500])

    posts = []
    for url, item in found.items():
        all_text = " ".join(item["texts"] + item["alts"])
        if keyword and keyword not in all_text:
            continue
        # Title: picture alt text is the cleanest; else the shortest text line
        title = next((a for a in item["alts"] if not keyword or keyword in a), "")
        if not title:
            short = [t for t in item["texts"] if not t.startswith("本專欄")]
            title = min(short, key=len) if short else ""
        # Excerpt: the long card text, without the fixed disclaimer
        longest = max(item["texts"], key=len) if item["texts"] else ""
        excerpt = DISCLAIMER.sub("", longest).strip()
        if excerpt.startswith(title):
            excerpt = excerpt[len(title):].strip()
        if not title:
            title = excerpt[:40]
        if not title:
            continue
        posts.append({
            "title": title,
            "url": url,
            "date": find_date(url, item["texts"], item["nearby"]),
            "excerpt": excerpt[:EXCERPT_LEN],
        })
    return posts


def load_old():
    """Read the saved list from the last run. Old files had no author field."""
    try:
        with open(OUT_JSON, encoding="utf-8") as f:
            posts = json.load(f).get("posts", [])
    except (OSError, ValueError):
        return []
    for p in posts:
        p.setdefault("author", "艦長 J")
    return posts


def send(text):
    """Send one Telegram message (skip if no secrets)."""
    if not TOKEN or not CHAT_ID:
        print("No TOKEN/CHAT_ID. Skip Telegram.")
        return
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": text}).encode()
    with urllib.request.urlopen(url, data=body, timeout=30) as r:
        print("Telegram reply:", r.status)


def build_html(posts, updated):
    """Make a simple, phone friendly page: one section per author."""
    sections = []
    for a in AUTHORS:
        rows = []
        for p in [p for p in posts if p["author"] == a["name"]]:
            new_tag = '<span class="new">NEW</span>' if p.get("new") else ""
            ex = f'<div class="x">{html.escape(p["excerpt"])}…</div>' if p.get("excerpt") else ""
            rows.append(
                f'<li><a href="{html.escape(p["url"])}">{html.escape(p["title"])}</a>{new_tag}'
                f'<div class="d">{html.escape(p["date"] or "date unknown")}</div>{ex}</li>'
            )
        sections.append(
            f'<h2 id="{html.escape(a["name"])}">{html.escape(a["name"])}</h2>'
            f'<ul>{"".join(rows) or "<li>No posts found.</li>"}</ul>'
        )
    nav = " · ".join(f'<a href="#{html.escape(a["name"])}">{html.escape(a["name"])}</a>' for a in AUTHORS)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>富果作者文章追蹤</title>
<style>
body{{font-family:system-ui,"Noto Sans TC",sans-serif;max-width:720px;margin:0 auto;padding:16px;color:#222;background:#fafafa}}
h1{{font-size:20px;margin:0 0 4px}} h2{{font-size:17px;margin:22px 0 8px;border-left:4px solid #1a5fb4;padding-left:8px}}
.u{{color:#888;font-size:13px;margin-bottom:8px}} .nav{{font-size:14px;margin-bottom:8px}}
ul{{list-style:none;padding:0;margin:0}} li{{background:#fff;border:1px solid #e5e5e5;border-radius:8px;padding:12px;margin-bottom:10px}}
a{{color:#1a5fb4;text-decoration:none;font-weight:600}} .d{{color:#888;font-size:12px;margin-top:4px}}
.x{{color:#555;font-size:13px;margin-top:6px}} .new{{background:#e01b24;color:#fff;font-size:11px;border-radius:4px;padding:1px 6px;margin-left:6px}}
@media (prefers-color-scheme:dark){{body{{background:#111;color:#ddd}}li{{background:#1c1c1c;border-color:#333}}a{{color:#78aeed}}.x{{color:#aaa}}}}
</style></head><body>
<h1>富果作者文章追蹤</h1>
<div class="u">最後變動：{updated}（來源：富果研究，只列標題與短摘要，全文請點連結）</div>
<div class="nav">{nav}</div>
{''.join(sections)}
</body></html>"""


def main():
    old = load_old()
    old_urls = {p["url"] for p in old}
    for p in old:
        p["new"] = False
    merged = {p["url"]: p for p in old}
    to_notify = []

    for a in AUTHORS:
        found = parse_posts(get_text(a["url"]), a["keyword"])
        print(f"{a['name']}: found {len(found)} posts.")
        if not found:
            # Do not wipe old data if the site is down or changed
            print(f"{a['name']}: no posts parsed. Keep old data.")
            continue
        # First time for this author: do not mark everything as NEW
        first_time = not any(p["author"] == a["name"] for p in old)
        for p in found:
            p["author"] = a["name"]
            p["new"] = (not first_time) and p["url"] not in old_urls
            if p["new"]:
                to_notify.append(p)
            merged[p["url"]] = p

    # Keep the newest posts per author
    posts = []
    for a in AUTHORS:
        mine = [p for p in merged.values() if p["author"] == a["name"]]
        mine.sort(key=lambda p: p.get("date", ""), reverse=True)
        posts += mine[:MAX_KEEP]

    # Write only when the list changed, so the repo does not get an empty commit every 2 hours.
    # ("updated" = time of the last change. Is the watcher alive? See the GitHub Actions run list.)
    try:
        with open(OUT_JSON, encoding="utf-8") as f:
            saved = json.load(f).get("posts", [])
    except (OSError, ValueError):
        saved = None
    if posts == saved:
        print(f"No change ({len(posts)} posts). Nothing saved.")
    else:
        updated = datetime.now(TW).strftime("%Y-%m-%d %H:%M")
        os.makedirs("docs", exist_ok=True)
        with open(OUT_JSON, "w", encoding="utf-8") as f:
            json.dump({"updated": updated, "posts": posts}, f, ensure_ascii=False, indent=1)
        with open(OUT_HTML, "w", encoding="utf-8") as f:
            f.write(build_html(posts, updated))
        print(f"Saved {len(posts)} posts. New: {len(to_notify)}")

    for p in to_notify[:5]:
        # A failed notice must not stop the save step in the workflow (it would notify again next run)
        try:
            send(f"📢 {p['author']} 有新文章\n{p['title']}\n{p['date']}\n{p['url']}")
        except Exception as e:  # noqa: BLE001
            print(f"Telegram send failed: {e}")


if __name__ == "__main__":
    main()
