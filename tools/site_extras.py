#!/usr/bin/env python3
"""
site_extras.py - the parts of the site that do not come from Squarespace.

Usage:
    python -I -P tools/site_extras.py <site-dir>

It does these things, all driven by tools/site.json:

  1. Builds /current-work/ from tools/current-work.html, wrapped in the
     header and footer of an existing page.
  2. Adds a "Current Work" link after "Home" in every page's navigation.
  3. Writes thenetwork/feed.xml from the blog posts and points the RSS links
     at it instead of at Squarespace's ?format=rss feed.
  4. Builds /donate/ from tools/donate.html, with Givebutter's giving form
     embedded, and points every Donate link and button at "donate_url"
     instead of at the Squarespace checkout. The Current Work page's own
     buttons use "current_work.donate_url" when that is set.
  5. Removes the Squarespace page sections listed in "remove_sections"
     (by data-section-id), for content that now lives on another page.
  6. Gives the pages listed under "heroes" a home-style top (blueprint grid,
     centred title, curved lower edge), and supplies the styling for the
     same hero on the Current Work and Donate pages.
  7. Gives the other pages whose header sits on a white section a blue header bar:
     the logo is white, so on those pages it could not be seen.
  8. Replaces each page listed under "moved_pages" with a redirect to its
     new address, and points every link to it there.
  9. Silences Squarespace's analytics calls (/api/census/...), which have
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
DONATE_DIR = "donate"
WIDGET_SCRIPT = ('<script async src="https://widgets.givebutter.com/latest.umd.cjs'
                 '?acct={acct}&amp;p=other"></script>')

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


GRID_IMAGE = "assets/img/Blue-Grid-Square-d9ac91e9.png"
# The home-style page top: the home page's blueprint grid behind a centred
# title, with a curved lower edge. The site header sits on top of it.
HERO_CSS = (
    '<style data-site-extras="hero">'
    '.sx-hero{position:relative;text-align:center;color:#fff;'
    'background:linear-gradient(rgba(18,44,84,.38),rgba(18,44,84,.38)),var(--sx-grid) center/cover,'
    'hsl(212.93,56.94%,28.24%);'
    'padding:calc(var(--header-height,110px) + 2.5vw) 6vw calc(4vw + 44px);'
    'clip-path:ellipse(95% 100% at 50% 0)}'
    'section.sx-hero.sx-hero h1{font-family:var(--heading-font-font-family,"Roboto Slab"),serif;color:#fff;margin:0;'
    'font-size:clamp(38px,5.2vw,76px);line-height:1.15;font-weight:400}'
    'section.sx-hero.sx-hero p{font-family:var(--body-font-font-family,"Roboto"),sans-serif;color:#fff;'
    'margin:16px auto 0;max-width:34em;font-size:clamp(18px,1.6vw,23px);line-height:1.5}'
    '@media(max-width:767px){.sx-hero{padding:calc(var(--header-height,90px) + 6vw) 6vw calc(8vw + 28px);'
    'clip-path:ellipse(130% 100% at 50% 0)}}'
    '</style>'
)
MAIN_TAG_RE = re.compile(r"<main\b[^>]*>")


def add_hero(text, rel, hero):
    """Put a home-style hero at the top of a Squarespace page (config "heroes")."""
    if 'class="sx-hero"' in text:
        return text, 0
    m = MAIN_TAG_RE.search(text)
    if not m:
        return text, 0
    sub = f"<p>{html.escape(hero['subtitle'])}</p>" if hero.get("subtitle") else ""
    block = (f'<section class="sx-hero" data-section-theme="black" '
             f'style="--sx-grid:url({root_prefix(rel)}{GRID_IMAGE})">'
             f"<h1>{html.escape(hero['title'])}</h1>{sub}</section>")
    extra = ""
    if hero.get("hide_block"):
        # Hide the page's own heading block, now said by the hero; close the
        # gap it leaves by starting the next block on the grid's first row;
        # and drop the space the section left for a header that sat on it.
        extra = (f'<style data-site-extras="hero-page">.fe-block-{hero["hide_block"]}{{display:none !important}}'
                 f'.fe-block-{hero["raise_block"]}{{grid-row-start:1 !important}}'
                 '#page .page-section{padding-top:0 !important}'
                 '#page .page-section .content-wrapper{padding-top:36px !important}</style>')
    text = text[:m.end()] + block + text[m.end():]
    return text.replace(HEADER_BAR, "").replace("</head>", extra + "</head>", 1), 1


HEADER_TAG_RE = re.compile(r'<header\b[^>]*\bid="header"[^>]*>')
HEADER_BAR = ('<style data-site-extras="header">#header{background-color:'
              'hsl(212.93,56.94%,28.24%) !important}</style>')


def fix_light_header(text):
    """Switch a white-themed (or unthemed) header to the dark theme, on a blue
    bar unless the page starts with a hero for it to sit on."""
    m = HEADER_TAG_RE.search(text)
    theme = re.search(r'data-section-theme="([^"]*)"', m.group(0)) if m else None
    if not theme or theme.group(1) not in ("white", ""):
        return text, 0
    tag = m.group(0).replace(theme.group(0), 'data-section-theme="black"')
    if theme.group(1):
        tag = re.sub(r'(class="\s*)white\b', r"\1black", tag, count=1)
    else:
        tag = re.sub(r'(class="\s*)(header\b)', r"\1black \2", tag, count=1)
    text = text[:m.start()] + tag + text[m.end():]
    if 'class="sx-hero"' in text:
        return text, 1
    return text.replace("</head>", HEADER_BAR + "</head>", 1), 1


def remove_sections(text, ids):
    """Cut out each <section data-test="page-section"> whose id is in `ids`."""
    count = 0
    for sid in ids:
        at = text.find(f'data-section-id="{sid}"')
        if at < 0:
            continue
        start = text.rfind("<section", 0, at)
        depth = 0
        for m in re.finditer(r"<section\b|</section>", text[start:]):
            depth += 1 if m.group(0)[1] != "/" else -1
            if depth == 0:
                text = text[:start] + text[start + m.end():]
                count += 1
                break
    return text, count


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
        new = deactivate(item).replace(" header-nav-item--homepage", "").replace(
            " header-menu-nav-item--homepage", "")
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

def build_page(site_dir, page_dir, cfg, nav_label, subs):
    """Write <page_dir>/index.html from tools/<page_dir>.html; True if it changed."""
    shell_path = os.path.join(site_dir, SHELL_PAGE, "index.html")
    body_path = os.path.join(HERE, page_dir + ".html")
    if not (os.path.exists(shell_path) and os.path.exists(body_path)):
        return False
    shell = read(shell_path)
    body = re.sub(r"^\s*<!--.*?-->\s*", "", read(body_path), flags=re.S)
    for key, value in dict(subs, ROOT="../").items():
        body = body.replace("{{" + key + "}}", html.escape(value))

    start = shell.index(">", shell.index("<main")) + 1
    end = shell.index("</main>")
    head, tail = shell[:start], shell[end:]

    title, desc = cfg["title"], html.escape(cfg.get("description", ""), quote=True)
    # The shell's own name and address, in every form the head uses them.
    old = re.search(r"<title>(.*?) &mdash; ", head).group(1)
    head = head.replace(f"{old} &mdash; ", f"{title} &mdash; ").replace(f"{old} \u2014 ", f"{title} \u2014 ")
    head = head.replace(f"{SITE_URL}/{SHELL_PAGE}", f"{SITE_URL}/{page_dir}")
    head = re.sub(r'<meta name="description" content="[^"]*"\s*/>',
                  f'<meta name="description" content="{desc}" />'
                  f'<meta property="og:description" content="{desc}"/>', head, count=1)
    # Givebutter's widget library, only on pages that use one of its tags.
    if "<givebutter-" in body and subs.get("ACCOUNT"):
        head = head.replace("</head>", WIDGET_SCRIPT.format(acct=html.escape(subs["ACCOUNT"])) + "</head>", 1)
    if 'class="sx-hero"' in body:
        head = head.replace("</head>", HERO_CSS + "</head>", 1)
    # The shell page links to itself as "./" and marks itself current.
    head = deactivate(head).replace('href="./"', f'href="../{SHELL_PAGE}/"')
    tail = tail.replace('href="./"', f'href="../{SHELL_PAGE}/"')

    page = (head + '\n<article class="page-regions" id="page-regions">\n'
            + body.strip() + "\n</article>\n" + tail)
    out = os.path.join(site_dir, page_dir, "index.html")
    if os.path.exists(out) and comparable(read(out), nav_label) == comparable(page, nav_label):
        return False
    write(out, page)
    print(f"  {page_dir}/index.html: built", flush=True)
    return True


def comparable(text, label):
    """A built page reduced to what build_page controls, for change detection:
    the nav link and the donate links are applied afterwards by run()."""
    return re.sub(r'href="(?:\.\./)*donate/"', "", SQSP_DONATE_RE.sub("", strip_nav(text, label)))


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


def moved_stub(url):
    """A page that sends visitors on to `url` (config "moved_pages")."""
    u = html.escape(url)
    return ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<title>This page has moved</title>\n'
            f'<link rel="canonical" href="{u}">\n'
            f'<meta http-equiv="refresh" content="0; url={u}">\n'
            '<meta name="robots" content="noindex">\n</head>\n<body>\n'
            f'<p>This page has moved to <a href="{u}">{u}</a>.</p>\n</body>\n</html>\n')


def run(site_dir):
    """Apply everything to site_dir; return the number of pages changed."""
    with open(os.path.join(HERE, "site.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    donate = cfg.get("donate_url", "").strip()
    cw, dp = cfg["current_work"], cfg.get("donate_page", {})
    label = cw["nav_label"]
    account = cfg.get("givebutter", {}).get("account", "")

    def donate_href(rel):
        """donate_url as a link from the page at `rel` ("/donate/" is on this site)."""
        return root_prefix(rel) + donate.lstrip("/") if donate.startswith("/") else donate

    # The Current Work page gives to its own campaign when one is set; with
    # nothing set at all it uses the same link as the other pages.
    cw_donate = cw.get("donate_url", "").strip() or donate_href(PAGE_DIR + "/index.html")
    if not cw_donate:
        m = SQSP_DONATE_RE.search(read(os.path.join(site_dir, "index.html")))
        cw_donate = m.group(0) if m else "../" + SHELL_PAGE + "/"
    built = [PAGE_DIR] if build_page(site_dir, PAGE_DIR, cw, label, {
        "DONATE_URL": cw_donate, "CAMPAIGN": cw.get("campaign", ""), "ACCOUNT": account}) else []
    if dp and build_page(site_dir, DONATE_DIR, dp, label, {
            "CAMPAIGN": dp.get("campaign", ""), "GIVEBUTTER_URL": dp.get("url", ""),
            "CLINIC_URL": cw.get("donate_url", ""), "ACCOUNT": account}):
        built.append(DONATE_DIR)
    changed = len(built)

    posts = build_feed(site_dir)
    print(f"  thenetwork/feed.xml: {posts} post(s)", flush=True)

    moved = cfg.get("moved_pages", {})
    moved_res = [(re.compile(r'href="(?:\.\./)*' + re.escape(d) + r'/?"'), f'href="{html.escape(u)}"')
                 for d, u in moved.items()]
    for full, rel in pages(site_dir):
        text = read(full)
        if rel.split("/")[0] in moved:
            # This page now lives on another site: leave a redirect behind.
            stub = moved_stub(moved[rel.split("/")[0]])
            if text != stub:
                write(full, stub)
                changed += 1
                print(f"  {rel}: now redirects to {moved[rel.split('/')[0]]}", flush=True)
            continue
        new, nav = add_nav(text, rel, label)
        for pattern, href in moved_res:
            new = pattern.sub(href, new)
        feed_href = f'href="{root_prefix(rel)}thenetwork/feed.xml"'
        new, rss = RSS_HREF_RE.subn(feed_href, new)
        if 'data-site-extras="census"' not in new:
            new = HEAD_RE.sub(lambda m: m.group(0) + CENSUS_STUB, new, count=1)
        new, cut = remove_sections(new, cfg.get("remove_sections", {}))
        if rel in cfg.get("heroes", {}):
            new, _ = add_hero(new, rel, cfg["heroes"][rel])
        new, bar = fix_light_header(new)
        if 'class="sx-hero"' in new and 'data-site-extras="hero"' not in new:
            new = new.replace("</head>", HERO_CSS + "</head>", 1)
        links = buttons = 0
        if donate:
            href = donate_href(rel)
            new, links = SQSP_DONATE_RE.subn(lambda m: html.escape(href), new)
            new, buttons = DONATE_BUTTON_RE.subn(lambda m: donate_button(m, href), new)
        if new != text:
            write(full, new)
            if rel.split("/")[0] not in built:
                changed += 1
            print(f"  {rel}: {nav} nav link(s), {rss} RSS link(s), "
                  f"{links + buttons} donate link(s), {cut} section(s) removed, {bar} header(s) fixed", flush=True)
    return changed


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(f"{run(os.path.abspath(sys.argv[1]))} page(s) changed.")
