# bildnetwork.org

The static site behind <https://bildnetwork.org>, captured from Squarespace
so it can be hosted and edited outside Squarespace. It is published with
GitHub Pages from the `main` branch of this repository.

Everything the site needs is in this repository: every page, the site CSS,
Squarespace's platform scripts, images in every size the pages use, fonts,
and the lazily loaded feature scripts. Nothing is fetched from Squarespace
at runtime.

## Layout

| Path | What it is |
| --- | --- |
| `index.html` | Home page (`/`) |
| `daf/`, `events/`, `connect-with-bild/`, ... | One folder per page, each with an `index.html` |
| `thenetwork/` | The blog: post, category and tag pages |
| `404.html` | The site's not-found page (GitHub Pages serves it automatically) |
| `CNAME` | Tells GitHub Pages to serve the site at `bildnetwork.org` |
| `assets/css/` | The site's own stylesheet |
| `assets/template/` | The Squarespace template bundle and its feature chunks |
| `assets/universal/` | Squarespace platform scripts and styles |
| `assets/components/` | Squarespace block components (forms, image effects, social links, ...) |
| `assets/img/`, `assets/fonts/` | Images (each size the pages reference) and web fonts |
| `tools/mirror.py` | Re-captures the site from Squarespace |
| `tools/embed_forms.py`, `tools/forms.json` | Swap the Squarespace form blocks for Google Forms |
| `current-work/` | The Current Work page, built from `tools/current-work.html` |
| `donate/` | The Donate page, built from `tools/donate.html`, with Givebutter's giving form embedded |
| `thenetwork/feed.xml` | The blog's RSS feed, built from the posts |
| `tools/site_extras.py`, `tools/site.json` | Build the Current Work and Donate pages, the nav link, the RSS feed and the donate links |

All links and asset references are relative, so the site works from the
root of a domain, from a sub-path such as `username.github.io/bildnetwork/`,
or straight from a folder on disk.

## Editing

Edit the HTML in place and push to `main`; GitHub Pages republishes within a
minute or two. To preview locally:

```bash
python -m http.server 8123 --bind 127.0.0.1
```

Then open <http://127.0.0.1:8123/>. Use `127.0.0.1` rather than `localhost`:
the Squarespace template bundle treats a host named `localhost` specially and
looks for its scripts in the wrong place.

## Forms

The DAF and Connect pages originally used Squarespace form blocks, which
only work on Squarespace. They are replaced by embedded Google Forms owned
by patrick@jajehgroup.com. `tools/forms.json` maps each Squarespace form id
to the Google Form that takes its place:

| Page | Google Form | Replaces Squarespace form id |
| --- | --- | --- |
| `daf/` | "DAF Form": Name, Phone, DAF Goal, newsletter opt-in | `6791199fc837f91415252c8e` |
| `connect-with-bild/` | "Enrollment": Name, Entity Name, Year Established, Industry, Website, Zipcode, Revenue, Project, Interests | `65a17ec67a678e53eb0fe693` |

Both forms collect the respondent's verified Google email, limit each person
to one response and only accept responses from signed-in Google accounts;
that sign-in requirement is the spam protection. Because a browser that
blocks third-party cookies may not show the sign-in inside the embedded
frame, every embed also carries an "open it in a new tab" link.

Responses land in each form's Responses tab (and a linked Google Sheet if
you add one there). Email notifications for new responses are switched on
for the owner, patrick@jajehgroup.com (Responses tab, three-dot menu, "Get
email notifications for new responses"). The forms cannot be shared with
bildnetwork@jajehgroup.com until that address is a full Google Workspace
user; Google refuses to share Forms with groups or aliases.

To point a page at a different form, change its `url` in `tools/forms.json`
(the responder link, with or without `?embedded=true`), adjust `height` to
the form's length, and run:

```bash
python -I -P tools/embed_forms.py .
```

## Current Work page, Donate page and RSS

These parts of the site do not exist on Squarespace. `tools/site_extras.py`
adds them, and `mirror.py` re-applies it after every refresh:

- **Current Work** (`/current-work/`): the page body is
  `tools/current-work.html`; the script wraps it in the Events page's header
  and footer and adds a "Current Work" link after "Home" in every menu. The
  nav label, page title and description are in `tools/site.json`.
- **RSS**: `thenetwork/feed.xml` is written from the blog posts, and the RSS
  links on the blog pages point at it.
- **Donate** (`/donate/`): donations go through Givebutter. The page body is
  `tools/donate.html`, which embeds the giving form for the general campaign
  (<https://givebutter.com/bild>, campaign code `BR6JTG`). `donate_url` in
  `tools/site.json` is `/donate/`, so every Donate link and the DAF page's
  button go to that page. The Current Work page's buttons go to the clinic's
  own campaign ("Kenya Medical Clinic", code `CWKQK5`), set as
  `current_work.donate_url`. The widget library needs only the Givebutter
  account ID (`givebutter.account`), which is public; no API key is used and
  none belongs in this repository.
- **Removed sections**: `remove_sections` in `tools/site.json` lists
  Squarespace page sections (by `data-section-id`) to cut from the copy. The
  home page's Partnerships section is removed this way; the partnerships are
  on the Current Work page instead.
- **Podcast**: the BusinessCake page moved to its own site,
  <https://businesscakepod.com> (repo `overtaxedgoose/businesscakepod.com`).
  `moved_pages` in `tools/site.json` turns `businesscake-podcast/` into a
  redirect and points the Podcast menu links at the new site.
- **Page tops**: Current Work, Donate and DAF open with the same hero as
  the home page (blueprint grid, centred title, curved lower edge). Pages
  made from `tools/*.html` use `<section class="sx-hero">`; a Squarespace
  page gets one by listing it under `heroes` in `tools/site.json`.
- **Header bar**: the logo is white, so on pages whose top section is
  white (DAF, the blog, Consulting & Coaching, the not-found page) it could
  not be seen. Those pages get a blue header bar with white menu text.
- **Analytics**: Squarespace's page-view calls (`/api/census/...`) are
  answered in the page so they no longer fail. No analytics are collected;
  add your own snippet if wanted.

After editing `tools/current-work.html`, `tools/donate.html` or `tools/site.json`, run:

```bash
python -I -P tools/site_extras.py .
```

## Refresh the copy from Squarespace

While the Squarespace site still exists, re-run the mirror to pick up any
content changes made there. It crawls Squarespace's own hostname for the
site (`salmon-blenny-h4hy.squarespace.com`), since `bildnetwork.org` now
serves this copy:

```bash
python -I -P tools/mirror.py .
```

It re-crawls the sitemap and every internal link, downloads all assets again,
rewrites the pages and re-applies the Google Forms and the site extras.
Commit the result.

## Domain and DNS

`bildnetwork.org` is registered at Namecheap. The apex points at GitHub
Pages with all four `A` records and HTTPS is enforced. `bild.network` is
registered at namerider.com and uses RedirHub's nameservers
(`ns1`/`ns2.dns-redirect.com`) to redirect to `https://www.bildnetwork.org`.

Still to do (checked 2026-12-12):

- `www.bildnetwork.org` is still a `CNAME` to Squarespace
  (`ext-cust.squarespace.com`), which redirects to `bildnetwork.org` for now
  but will break when the Squarespace site is cancelled. Change it to a
  `CNAME` to `overtaxedgoose.github.io`. The `bild.network` redirect goes
  through `www`, so it depends on this too.

## Email

Email for `@bildnetwork.org` is handled by Namecheap's free email forwarding
(the `eforward*.registrar-servers.com` MX records). Forwarders, including a
catch-all, are managed in the Namecheap dashboard under Domain List > Manage >
Redirect Email. `bild.network` has no mail records.

The plan is to add both domains to the jajehgroup.com Google Workspace as
user alias domains, so every Workspace user and group also receives (and can
send as) the same name `@bildnetwork.org` and `@bild.network`:

1. Google Admin > Account > Domains > Manage domains > Add a domain, type
   "User alias domain", once for each domain. Google gives a verification
   `TXT` record for each.
2. Add each `TXT` record at that domain's DNS and verify in Admin.
3. Only after a domain is verified, point its mail at Google: `MX` `@` to
   `smtp.google.com` priority 1 (replacing the Namecheap forwarding on
   `bildnetwork.org`), and `TXT` `@` `v=spf1 include:_spf.google.com ~all`
   (replacing the forwarding SPF record).
4. Admin > Apps > Google Workspace > Gmail > Authenticate email: generate a
   DKIM key per domain, add the `google._domainkey` `TXT` record, start
   authentication. Add a `_dmarc` `TXT` record, starting with
   `v=DMARC1; p=none`.
5. Any Namecheap forwarder whose name is not a Workspace user, alias or
   group stops working at step 3; add those names as aliases or groups in
   Workspace first.

`bild.network` cannot take `MX` or `TXT` records while it is on RedirHub's
nameservers unless they are added in a RedirHub account. Otherwise switch
its nameservers at namerider.com to a DNS host that can hold the mail
records, and recreate the web redirect there.

## What still depends on Squarespace

- **`www.bildnetwork.org`** (see Domain and DNS above).
- **Cart, search and account** pages (`/cart`, `/search`, `/account`) are not
  included; the site does not use them.

Donations, forms, RSS and analytics no longer touch Squarespace.
