# Watch new posts by 艦長 J (Jonah Cheng) on Fugle blog.
# - Saves the post list to docs/captain.json
# - Builds a simple web page docs/captain.html (for GitHub Pages)
# - Sends a Telegram message when a new post appears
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
AUTHOR_URL = "https://blog.fugle.tw/author/jonah-cheng"
SITE = "https://blog.fugle.tw"
KEYWORD = "艦長"          # keep only posts whose title has this word
MAX_KEEP = 50             # how many posts to keep in the list
EXCERPT_LEN = 80          # short excerpt only (respect the author's copyright)
OUT_JSON = "docs/captain.json"
OUT_HTML = "docs/captain.html"

TOKEN = os.environ.get("TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
TW = timezone(timedelta(hours=8))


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


DISCLAIMER = re.compile(r"本專欄由作者.*?千萬不要被我影響。\s*(＊＊＊)?", re.S)


def find_date(url, texts):
    """Get the post date from the link, or from the text."""
    m = re.search(r"(20\d\d)-(\d\d)-(\d\d)", url)
    if m:
        return "-".join(m.groups())
    for t in texts:
        m = re.search(r"(20\d\d)\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{1,2})", t)
        if m:
            y, mo, d = m.groups()
            return f"{y}-{int(mo):02d}-{int(d):02d}"
    return ""


def parse_posts(page):
    """Find post links, titles, dates and a short excerpt on the author page."""
    found = {}  # url -> {"texts": [...], "alts": [...]}
    # Each post link looks like href="/post/xxxx"; one post can have many links
    for m in re.finditer(r'href="(/post/[^"#?]+)"[^>]*>(.*?)</a>', page, re.S):
        url = SITE + m.group(1)
        raw = m.group(2)
        item = found.setdefault(url, {"texts": [], "alts": []})
        item["alts"] += [html.unescape(a) for a in re.findall(r'alt="([^"]+)"', raw)]
        text = clean(raw)
        if text:
            item["texts"].append(text)

    posts = []
    for url, item in found.items():
        all_text = " ".join(item["texts"] + item["alts"])
        if KEYWORD not in all_text:
            continue
        # Title: picture alt text is the cleanest; else a short text line
        title = next((a for a in item["alts"] if KEYWORD in a), "")
        if not title:
            short = [t for t in item["texts"] if not t.startswith("本專欄")]
            title = min(short, key=len) if short else ""
        # Excerpt: the long card text, without the fixed disclaimer
        longest = max(item["texts"], key=len) if item["texts"] else ""
        excerpt = DISCLAIMER.sub("", longest).strip()
        if not title:
            title = excerpt[:40]
        if excerpt == title:
            excerpt = ""
        posts.append({
            "title": title,
            "url": url,
            "date": find_date(url, item["texts"]),
            "excerpt": excerpt[:EXCERPT_LEN],
        })
    return posts


def load_old():
    """Read the saved list from the last run."""
    try:
        with open(OUT_JSON, encoding="utf-8") as f:
            return json.load(f).get("posts", [])
    except (OSError, ValueError):
        return []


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
    """Make a simple, phone friendly page."""
    rows = []
    for p in posts:
        new_tag = '<span class="new">NEW</span>' if p.get("new") else ""
        rows.append(
            f'<li><a href="{html.escape(p["url"])}">{html.escape(p["title"])}</a>{new_tag}'
            f'<div class="d">{html.escape(p["date"] or "date unknown")}</div>'
            + (f'<div class="x">{html.escape(p["excerpt"])}…</div>' if p.get("excerpt") else "")
            + '</li>'
        )
    return f"""<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>艦長 J 文章追蹤</title>
<style>
body{{font-family:system-ui,"Noto Sans TC",sans-serif;max-width:720px;margin:0 auto;padding:16px;color:#222;background:#fafafa}}
h1{{font-size:20px;margin:0 0 4px}} .u{{color:#888;font-size:13px;margin-bottom:16px}}
ul{{list-style:none;padding:0}} li{{background:#fff;border:1px solid #e5e5e5;border-radius:8px;padding:12px;margin-bottom:10px}}
a{{color:#1a5fb4;text-decoration:none;font-weight:600}} .d{{color:#888;font-size:12px;margin-top:4px}}
.x{{color:#555;font-size:13px;margin-top:6px}} .new{{background:#e01b24;color:#fff;font-size:11px;border-radius:4px;padding:1px 6px;margin-left:6px}}
@media (prefers-color-scheme:dark){{body{{background:#111;color:#ddd}}li{{background:#1c1c1c;border-color:#333}}a{{color:#78aeed}}.x{{color:#aaa}}}}
</style></head><body>
<h1>艦長 J 文章追蹤</h1>
<div class="u">Updated: {updated}（來源：富果研究，只列標題與短摘要，全文請點連結）</div>
<ul>{''.join(rows) or '<li>No posts found.</li>'}</ul>
</body></html>"""


def main():
    page = get_text(AUTHOR_URL)
    found = parse_posts(page)
    print(f"Found {len(found)} posts on the page.")
    if not found:
        # Do not wipe the old list if the site is down or changed
        print("No posts parsed. Keep old data. Check the page layout if this repeats.")
        return

    old = load_old()
    old_urls = {p["url"] for p in old}
    new_posts = [p for p in found if p["url"] not in old_urls]

    # Merge old and new; only posts found new in THIS run get the NEW tag
    for p in old:
        p["new"] = False
    for p in found:
        p["new"] = p["url"] not in old_urls
    merged = {p["url"]: p for p in old}
    for p in found:
        merged[p["url"]] = p
    posts = sorted(merged.values(), key=lambda p: p.get("date", ""), reverse=True)[:MAX_KEEP]

    updated = datetime.now(TW).strftime("%Y-%m-%d %H:%M")
    os.makedirs("docs", exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"updated": updated, "posts": posts}, f, ensure_ascii=False, indent=1)
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(build_html(posts, updated))
    print(f"Saved {len(posts)} posts. New: {len(new_posts)}")

    # First run: old list is empty, so do not spam every post
    if old and new_posts:
        for p in new_posts[:5]:
            send(f"📢 艦長 J 有新文章\n{p['title']}\n{p['date']}\n{p['url']}")


if __name__ == "__main__":
    main()
