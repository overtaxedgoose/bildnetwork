#!/usr/bin/env python3
"""
site_extras.py - the parts of the site that do not come from Squarespace.

Usage:
    python -I -P tools/site_extras.py <site-dir>

It does five things, all driven by tools/site.json:

  1. Builds /current-work/ from tools/current-work.html, wrapped in the
     header and footer of an existing page.
  2. Adds a "Current Work" link after "Home" in every page's navigation.
  3. Writes thenetwork/feed.xml from the blog posts and points the RSS links
     at it instead of at Squarespace's ?format=rss feed.
  4. If "donate_url" is set, points every Donate link and button at it
     instead of at the Squarespace checkout. The Current Work page's own
     buttons use "current_work.donate_url" when that is set.
  5. Silences Squarespace's analytics calls (/api/census/...), which have
     no server to answer them here.

Safe to run repeatedly, and mirror.py runs it automatically after
refreshing the copy from Squarespace.
"""
import email.utils
import datetime
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SITE_URL = "https://bildnetwork.org"
SHELL_PAGE = "events"         # page whose header and footer the new page borrows
PAGE_DIR = "current-work"

SQSP_DONATE_RE = re.compile(r'https://[a-z0-9-]+\.squarespace\.com/checkout/donate\?donatePageId=[0-9a-f]+')
RSS_HREF_RE = re.compile(r'href="(?:https?://(?:www\.)?bildnetwork\.org)?/thenetwork/?\?format=rss"')
NAV_ITEM_RE = re.compile(r'<div class="(?:container )?header-(?:menu-)?nav-item header-(?:menu-)?nav-item--collection[^"]*">')
DONATE_BUTTON_RE = re.compile(
    r'<button\s+class="(sqs-donation-lightbox-trigger[^"]*)"[^>]*>(.*?)</button>', re.S)
HEAD_RE = re.compile(r"<head\b[^>]*>")
# Squarespace's scripts report page views to /api/census/ on its own servers.
# This copy has no such endpoint, so answer those calls locally instead of
# letting each page load fire requests that fail.
CENSUS_STUB = (
    '<script data-site-extras="census">(function(){'
    'var hit=function(u){return String(u&&u.url||u).indexOf("/api/census/")!==-1};'
    'var f=window.fetch;if(f)window.fetch=function(u){'
    'return hit(u)?Promise.resolve(new Response("{}",{status:200})):f.apply(this,arguments)};'
    'var b=navigator.sendBeacon;if(b)navigator.sendBeacon=function(u){'
    'return hit(u)?true:b.apply(this,arguments)};'
    'var o=XMLHttpRequest.prototype.open,s=XMLHttpRequest.prototype.send;'
    'XMLHttpRequest.prototype.open=function(m,u){this.__census=hit(u);return o.apply(this,arguments)};'
    'XMLHttpRequest.prototype.send=function(){if(!this.__census)return s.apply(this,arguments)};'
    '})();</script>'
)
DIV_RE = re.compile(r'<div\b|</div>', re.I)


def find_div_end(text, start):
    """Index just past the </div> that closes the <div> starting at `start`."""
    depth = 0
    for m in DIV_RE.finditer(text, start):
        depth += 1 if m.group(0)[1] != "/" else -1
        if depth == 0:
            return m.end()
    return -1


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def pages(site_dir):
    """Yield (absolute path, path relative to site_dir with / separators)."""
    for root, dirs, files in os.walk(site_dir):
        dirs[:] = sorted(d for d in dirs if d not in ("assets", "tools", ".git", ".claude"))
        for name in sorted(files):
            if name.endswith(".html"):
                full = os.path.join(root, name)
                yield full, os.path.relpath(full, site_dir).replace(os.sep, "/")


def root_prefix(rel):
    """Relative path from the page at `rel` back to the site root ('' or '../' ...)."""
    return "../" * rel.count("/")


def deactivate(item):
    """Strip the 'this is the current page' markers from a nav item."""
    item = re.sub(r'\s+header-(?:menu-)?nav-item--active', "", item)
    return re.sub(r'\s*aria-current="page"', "", item)


# --------------------------------------------------------------- navigation

def add_nav(text, rel, label):
    """Insert the Current Work link after each Home link in the page's menus."""
    href = root_prefix(rel) + PAGE_DIR + "/"
    is_self = rel == PAGE_DIR + "/index.html"
    pieces, pos, count = [], 0, 0
    for m in NAV_ITEM_RE.finditer(text):
        if m.start() < pos:
            continue
        end = find_div_end(text, m.start())
        item = text[m.start():end]
        if re.sub(r"<[^>]+>|\s+", "", item) != "Home":
            continue
        # Already there? (the next nav item is ours)
        nxt = NAV_ITEM_RE.search(text, end)
        if nxt and re.sub(r"<[^>]+>|\s+", "", text[nxt.start():find_div_end(text, nxt.start())]) \
                == label.replace(" ", ""):
            continue
        new = deactivate(item)
        new = re.sub(r'href="[^"]*"', f'href="{href}"', new, count=1)
        new = re.sub(r'Home(\s*</)', lambda g: label + g.group(1), new, count=1)
        if is_self:
            new = new.replace('--collection"', '--collection header-nav-item--active"', 1) \
                if "header-menu-nav-item" not in new else \
                new.replace('--collection"', '--collection header-menu-nav-item--active"', 1)
            new = new.replace(f'href="{href}"', f'href="{href}" aria-current="page"', 1)
        gap = re.search(r"\s*$", text[:m.start()]).group(0)
        pieces += [text[pos:end], gap, new]
        pos = end
        count += 1
    pieces.append(text[pos:])
    return "".join(pieces), count


# ----------------------------------------------------------- current work

def build_page(site_dir, cfg, donate_url):
    """Write current-work/index.html; return True if it changed."""
    shell_path = os.path.join(site_dir, SHELL_PAGE, "index.html")
    body_path = os.path.join(HERE, "current-work.html")
    if not (os.path.exists(shell_path) and os.path.exists(body_path)):
        return False
    shell = read(shell_path)
    body = re.sub(r"^\s*<!--.*?-->\s*", "", read(body_path), flags=re.S)
    body = body.replace("{{DONATE_URL}}", html.escape(donate_url)).replace("{{ROOT}}", "../")

    start = shell.index(">", shell.index("<main")) + 1
    end = shell.index("</main>")
    head, tail = shell[:start], shell[end:]

    title, desc = cfg["title"], html.escape(cfg.get("description", ""), quote=True)
    # The shell's own name and address, in every form the head uses them.
    old = re.search(r"<title>(.*?) &mdash; ", head).group(1)
    head = head.replace(f"{old} &mdash; ", f"{title} &mdash; ").replace(f"{old} — ", f"{title} — ")
    head = head.replace(f"{SITE_URL}/{SHELL_PAGE}", f"{SITE_URL}/{PAGE_DIR}")
    head = re.sub(r'<meta name="description" content="[^"]*"\s*/>',
                  f'<meta name="description" content="{desc}" />'
                  f'<meta property="og:description" content="{desc}"/>', head, count=1)
    # The shell page links to itself as "./" and marks itself current.
    head = deactivate(head).replace('href="./"', f'href="../{SHELL_PAGE}/"')
    tail = tail.replace('href="./"', f'href="../{SHELL_PAGE}/"')

    page = (head + '\n<article class="page-regions" id="page-regions">\n'
            + body.strip() + "\n</article>\n" + tail)
    out = os.path.join(site_dir, PAGE_DIR, "index.html")
    if os.path.exists(out) and strip_nav(read(out), cfg["nav_label"]) == strip_nav(page, cfg["nav_label"]):
        return False
    write(out, page)
    return True


def strip_nav(text, label):
    """The page without its Current Work nav items, for change detection."""
    out, pos = [], 0
    for m in NAV_ITEM_RE.finditer(text):
        end = find_div_end(text, m.start())
        if re.sub(r"<[^>]+>|\s+", "", text[m.start():end]) == label.replace(" ", ""):
            out.append(text[pos:m.start()].rstrip())
            pos = end
    out.append(text[pos:])
    return "".join(out)


# -------------------------------------------------------------------- feed

def meta(text, attr, name):
    m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', text)
    return html.unescape(m.group(1)) if m else ""


def build_feed(site_dir):
    """Write thenetwork/feed.xml from the blog posts; return the post count."""
    posts = []
    for full, rel in pages(site_dir):
        if not rel.startswith("thenetwork/") or "/category/" in rel or "/tag/" in rel:
            continue
        text = read(full)
        date = meta(text, "itemprop", "datePublished")
        if not date:
            continue
        when = datetime.datetime.strptime(date, "%Y-%m-%dT%H:%M:%S%z")
        posts.append((when, {
            "title": meta(text, "itemprop", "headline"),
            "link": meta(text, "property", "og:url"),
            "desc": meta(text, "property", "og:description"),
            "author": meta(text, "itemprop", "author"),
        }))
    posts.sort(key=lambda p: p[0], reverse=True)
    esc = lambda s: html.escape(s, quote=False)
    items = "".join(
        "    <item>\n"
        f"      <title>{esc(p['title'])}</title>\n"
        f"      <link>{esc(p['link'])}</link>\n"
        f"      <guid isPermaLink=\"true\">{esc(p['link'])}</guid>\n"
        f"      <pubDate>{email.utils.format_datetime(when)}</pubDate>\n"
        f"      <dc:creator>{esc(p['author'])}</dc:creator>\n"
        f"      <description>{esc(p['desc'])}</description>\n"
        "    </item>\n"
        for when, p in posts)
    feed = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        "    <title>/bild/</title>\n"
        f"    <link>{SITE_URL}/thenetwork/</link>\n"
        "    <description>The network: founders, bilders and organizations connected with /bild/</description>\n"
        f'    <atom:link href="{SITE_URL}/thenetwork/feed.xml" rel="self" type="application/rss+xml"/>\n'
        + items +
        "  </channel>\n"
        "</rss>\n")
    out = os.path.join(site_dir, "thenetwork", "feed.xml")
    if not os.path.exists(out) or read(out) != feed:
        write(out, feed)
    return len(posts)


# --------------------------------------------------------------------- run

def donate_button(m, url):
    cls = m.group(1).replace("sqs-donation-lightbox-trigger ", "")
    return f'<a class="{cls}" href="{html.escape(url)}">{m.group(2)}</a>'


def run(site_dir):
    """Apply everything to site_dir; return the number of pages changed."""
    with open(os.path.join(HERE, "site.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    donate = cfg.get("donate_url", "").strip()
    cw = cfg["current_work"]

    # The Current Work page gives to its own campaign when one is set; with
    # nothing set at all it uses the same link as the other pages.
    fallback = cw.get("donate_url", "").strip() or donate
    if not fallback:
        m = SQSP_DONATE_RE.search(read(os.path.join(site_dir, "index.html")))
        fallback = m.group(0) if m else "../" + SHELL_PAGE + "/"
    changed = 1 if build_page(site_dir, cw, fallback) else 0
    if changed:
        print(f"  {PAGE_DIR}/index.html: built", flush=True)

    posts = build_feed(site_dir)
    print(f"  thenetwork/feed.xml: {posts} post(s)", flush=True)

    for full, rel in pages(site_dir):
        text = read(full)
        new, nav = add_nav(text, rel, cw["nav_label"])
        feed_href = f'href="{root_prefix(rel)}thenetwork/feed.xml"'
        new, rss = RSS_HREF_RE.subn(feed_href, new)
        if 'data-site-extras="census"' not in new:
            new = HEAD_RE.sub(lambda m: m.group(0) + CENSUS_STUB, new, count=1)
        links = buttons = 0
        if donate:
            new, links = SQSP_DONATE_RE.subn(lambda m: html.escape(donate), new)
            new, buttons = DONATE_BUTTON_RE.subn(lambda m: donate_button(m, donate), new)
        if new != text:
            write(full, new)
            if rel != PAGE_DIR + "/index.html":
                changed += 1
            print(f"  {rel}: {nav} nav link(s), {rss} RSS link(s), "
                  f"{links + buttons} donate link(s)", flush=True)
    return changed


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(f"{run(os.path.abspath(sys.argv[1]))} page(s) changed.")
