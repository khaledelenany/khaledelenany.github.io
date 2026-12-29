#!/usr/bin/env python3
"""Static site generator for an Instagram archive.

Reads either
  * a normalized dataset (--data data/sample-posts.json), or
  * a raw Instagram "Download your information" export directory (--source path/to/export),
    HTML export first, JSON export as a fallback,

and writes plain static HTML to --out (default: dist). Standard library only, so the
GitHub Actions workflow can run it with a stock python3.

Design rule: a missing field never fails the build. Every post is parsed and rendered
inside a guard; anything unreadable is skipped and reported at the end.
"""

import argparse
import base64
import html
import json
import os
import re
import shutil
import sys
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlparse

try:  # optional: only used to record image dimensions
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

# ---------------------------------------------------------------- site defaults

DEFAULT_SITE = {
    "title_ar": "الأرشيف",
    "title_en": "The Archive",
    "tagline_ar": "أرشيف المنشورات، مرتّب بالتاريخ.",
    "tagline_en": "Posts, kept in order.",
    "handle": "",
    "lang": "ar",
}

AR_MONTHS = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]

DATE_FORMATS = [
    "%b %d, %Y %I:%M %p",
    "%b %d, %Y",
    "%d %b %Y %I:%M %p",
    "%d %b %Y",
    "%B %d, %Y %I:%M %p",
    "%B %d, %Y",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
]

LAZY = True  # set from --no-lazy; off only for screenshot builds
DRAFT = False  # set from --draft: adds the draft banner and a noindex tag to every page

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm"}

POST_URL_RE = re.compile(
    r"^https?://(?:www\.)?instagram\.com/(?:[^/]+/)?(p|reel|tv)/([A-Za-z0-9_-]+)/?", re.I
)


# ---------------------------------------------------------------- small helpers

def esc(text):
    return html.escape(text or "", quote=True)


# Instagram's JSON export is UTF-8 bytes that were decoded as Windows-1252. The result mixes
# real cp1252 characters (U+2026 for 0x85) with latin-1 control characters, so neither codec
# alone can encode it back. This table maps both halves to the byte each character came from.
_MOJIBAKE_BYTES = {}
for _b in range(256):
    try:
        _MOJIBAKE_BYTES.setdefault(bytes([_b]).decode("cp1252"), _b)
    except UnicodeDecodeError:
        continue
for _b in (0x81, 0x8D, 0x8F, 0x90, 0x9D):
    _MOJIBAKE_BYTES.setdefault(chr(_b), _b)

MOJIBAKE_MARKERS = ("\u00c3", "\u00d8", "\u00d9", "\u00c2", "\u00e2\u0080")


def fix_mojibake(text):
    """Repair a caption that was decoded with the wrong encoding, and leave clean text alone."""
    if not text or not any(marker in text for marker in MOJIBAKE_MARKERS):
        return text
    try:
        raw = bytes(_MOJIBAKE_BYTES[ch] for ch in text)
    except KeyError:
        return text
    try:
        repaired = raw.decode("utf-8")
    except UnicodeDecodeError:
        return text
    return repaired if not any(marker in repaired for marker in MOJIBAKE_MARKERS) else text


def parse_date(value):
    """Return a naive datetime in local time, or None. Never raises."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value)).astimezone().replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit() and len(text) >= 9:
        return parse_date(int(text))
    cleaned = re.sub(r"\s+", " ", text.replace("UTC", "").strip())
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    return None


def looks_like_date(text):
    return bool(text) and parse_date(text) is not None and len(text) < 40


def slugify(post):
    code = post.get("shortcode")
    dt = post.get("date")
    if code:
        stem = code
    else:
        stem = unicodedata.normalize("NFKD", post.get("caption_ar") or post.get("caption_en") or "")
        stem = re.sub(r"[^a-zA-Z0-9]+", "-", stem).strip("-").lower()[:40]
        digest = "%04d" % (abs(hash(json.dumps(post.get("images", []), sort_keys=True))) % 10000)
        # non-Latin captions (Arabic) leave nothing usable for a filename, so fall back to the digest
        stem = "%s-%s" % (stem, digest) if stem else "post-%s" % digest
    if dt:
        return "%s-%s" % (dt.strftime("%Y-%m-%d"), stem)
    return stem


def ar_date(dt):
    if not dt:
        return "بدون تاريخ"
    return "%d %s %d" % (dt.day, AR_MONTHS[dt.month - 1], dt.year)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S") if dt else ""


# ---------------------------------------------------------------- HTML export reader

class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "text")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.children = []
        self.parent = parent
        self.text = []

    def iter(self):
        yield self
        for child in self.children:
            yield from child.iter()

    def find_all(self, tag):
        return [n for n in self.iter() if n.tag == tag]

    def text_content(self):
        parts = list(self.text)
        for child in self.children:
            parts.append(child.text_content())
        return " ".join(p.strip() for p in parts if p and p.strip())

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent


class TreeBuilder(HTMLParser):
    VOID = {"br", "img", "meta", "link", "hr", "input", "source"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].text.append(data)


def count_post_anchors(node):
    return sum(1 for a in node.find_all("a") if POST_URL_RE.match((a.attrs.get("href") or "").strip()))


def post_block(anchor):
    """The largest ancestor that still contains exactly one Instagram post link.

    Instagram's export wraps each post in a div, but the class names and nesting change
    between export versions. Counting links instead of trusting markup survives that, and
    it keeps multi-image posts together (all images stay inside one block).
    """
    node = anchor
    while node.parent is not None and node.parent.tag != "#root":
        parent = node.parent
        if count_post_anchors(parent) != 1:
            break
        node = parent
    return node


def read_html_posts(path):
    """Pull posts out of one Instagram HTML export page. Returns a list of raw dicts."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            markup = fh.read()
    except OSError:
        return []

    builder = TreeBuilder()
    try:
        builder.feed(markup)
    except Exception:
        pass
    root = builder.root
    base_dir = os.path.dirname(os.path.abspath(path))
    posts = []
    seen = set()

    for anchor in root.find_all("a"):
        href = (anchor.attrs.get("href") or "").strip()
        match = POST_URL_RE.match(href)
        if not match:
            continue
        shortcode = match.group(2)
        if shortcode in seen:
            continue
        seen.add(shortcode)

        container = post_block(anchor)

        images = []
        for img in container.find_all("img"):
            src = (img.attrs.get("src") or img.attrs.get("data-src") or "").strip()
            if not src or src.startswith(("data:", "http://", "https://")):
                if src.startswith(("http://", "https://")):
                    images.append(src)
                continue
            resolved = os.path.normpath(os.path.join(base_dir, src.replace("/", os.sep)))
            images.append(resolved)

        texts = []
        for node in container.iter():
            for chunk in node.text:
                chunk = chunk.strip()
                if chunk and chunk not in texts:
                    texts.append(chunk)

        date = None
        caption_parts = []
        for chunk in texts:
            if chunk.lower() in ("post", "reel", "igtv", "video", "shared post", "shared reel"):
                continue
            if date is None and looks_like_date(chunk):
                date = parse_date(chunk)
                continue
            caption_parts.append(chunk)

        caption = "\n".join(caption_parts).strip()
        posts.append(
            {
                "shortcode": shortcode,
                "permalink": "https://www.instagram.com/%s/%s/" % (match.group(1), shortcode),
                "date": date,
                "caption": caption,
                "images": images,
                "media_type": "image",
            }
        )
    return posts


def find_export_files(root_dir):
    html_files, json_files = [], []
    for dirpath, _dirnames, filenames in os.walk(root_dir):
        for name in filenames:
            lower = name.lower()
            if lower.endswith(".html") and lower.startswith("posts"):
                html_files.append(os.path.join(dirpath, name))
            elif lower.endswith(".json") and lower.startswith("posts"):
                json_files.append(os.path.join(dirpath, name))
    return sorted(html_files), sorted(json_files)


def read_json_posts(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            payload = json.load(fh)
    except (OSError, ValueError):
        return []
    if isinstance(payload, dict):
        payload = payload.get("posts") or payload.get("data") or []
    if not isinstance(payload, list):
        return []
    base_dir = os.path.dirname(os.path.abspath(path))
    posts = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        media = item.get("media") or []
        images = []
        for entry in media:
            if not isinstance(entry, dict):
                continue
            uri = entry.get("uri") or entry.get("path") or ""
            if not uri:
                continue
            resolved = os.path.normpath(os.path.join(base_dir, uri.replace("/", os.sep)))
            images.append(resolved)
        caption = fix_mojibake(item.get("title") or item.get("caption") or "")
        posts.append(
            {
                "shortcode": None,
                "permalink": item.get("permalink") or None,
                "date": parse_date(item.get("creation_timestamp") or item.get("date")),
                "caption": caption.strip(),
                "images": images,
                "media_type": item.get("media_type") or "image",
            }
        )
    return posts


# ---------------------------------------------------------------- normalization

def normalize(raw_posts, copy_media, media_root_rel):
    """Turn raw post dicts into render-ready dicts, copying media into the output tree."""
    posts = []
    for raw in raw_posts:
        try:
            date = raw.get("date")
            if isinstance(date, str):
                date = parse_date(date)
            caption = (raw.get("caption_ar") or raw.get("caption") or "").strip()
            caption_en = (raw.get("caption_en") or "").strip()

            images = []
            for index, src in enumerate(raw.get("images") or []):
                if not src:
                    continue
                if src.startswith(("http://", "https://")):
                    images.append({"href": src, "w": None, "h": None})
                    continue
                if not os.path.isfile(src):
                    continue
                ext = os.path.splitext(src)[1].lower()
                if ext not in IMAGE_EXT:
                    continue
                name = "%02d%s" % (index + 1, ext)
                rel = os.path.join(media_root_rel, name).replace(os.sep, "/")
                width = height = None
                if Image is not None:
                    try:
                        with Image.open(src) as im:
                            width, height = im.size
                    except Exception:
                        pass
                images.append({"src": src, "href": rel, "w": width, "h": height})

            post = {
                "shortcode": raw.get("shortcode"),
                "permalink": raw.get("permalink"),
                "date": date,
                "caption_ar": caption,
                "caption_en": caption_en,
                "images": images,
            }
            if not images and not caption:
                continue
            post["slug"] = slugify(post)
            # media lives under media/<slug>/, so build the public hrefs once the slug is known
            for image in images:
                if "src" in image:
                    image["href"] = "%s/%s/%s" % (
                        media_root_rel,
                        post["slug"],
                        os.path.basename(image["src"]),
                    )
            posts.append(post)
        except Exception as exc:  # never let one bad post stop the build
            print("  ! skipped a post: %s" % exc, file=sys.stderr)

    # newest first; undated posts sink to the bottom but stay in the archive
    posts.sort(key=lambda p: (p["date"] is not None, p["date"] or datetime.min), reverse=True)

    for post in posts:
        dest_dir = os.path.join(copy_media, post["slug"])
        for image in post["images"]:
            if "src" not in image:
                continue
            os.makedirs(dest_dir, exist_ok=True)
            target = os.path.join(dest_dir, os.path.basename(image["href"]))
            try:
                shutil.copy2(image["src"], target)
            except OSError:
                image["href"] = None
    return posts


# ---------------------------------------------------------------- rendering

def page_shell(site, root, title, body, description=""):
    full_title = "%s · %s" % (title, site["title_ar"]) if title else site["title_ar"]
    handle = site.get("handle") or ""
    robots = '<meta name="robots" content="noindex, nofollow">\n' if DRAFT else ""
    banner = (
        '<div class="draft-note" role="note">\n'
        '  <p class="draft-ar">نسخة تجريبية · المنشورات هنا نماذج توضيحية، والأرشيف الحقيقي قيد الإضافة.</p>\n'
        '  <p class="draft-en" dir="ltr" lang="en">Draft preview · these posts are placeholders while the real archive is being added.</p>\n'
        '</div>\n'
    ) if DRAFT else ""
    return """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta property="og:title" content="{title}">
<meta property="og:type" content="website">
{robots}<link rel="stylesheet" href="{root}assets/style.css">
</head>
<body>
{banner}<header class="site-head">
  <a class="brand" href="{root}index.html">
    <span class="brand-ar">{title_ar}</span>
    <span class="brand-en" dir="ltr" lang="en">{title_en}</span>
  </a>
  <nav>
    <a href="{root}index.html">الرئيسية</a>
    <a href="{root}archive.html">الأرشيف</a>
  </nav>
</header>
<main>
{body}
</main>
<footer class="site-foot">
  <span dir="ltr" lang="en">{handle}</span>
  <span>أرشيف شخصي · <span dir="ltr" lang="en">personal archive</span></span>
</footer>
</body>
</html>
""".format(
        robots=robots,
        banner=banner,
        title=esc(full_title),
        description=esc(description),
        root=root,
        body=body,
        title_ar=esc(site["title_ar"]),
        title_en=esc(site["title_en"]),
        handle=esc(handle),
    )


def image_tag(image, root, alt, sizes="100vw"):
    if not image.get("href"):
        return ""
    dims = ""
    if image.get("w") and image.get("h"):
        dims = ' width="%d" height="%d"' % (image["w"], image["h"])
    return '<img src="%s%s" alt="%s"%s loading="%s" decoding="async">' % (
        root,
        esc(image["href"]),
        esc(alt),
        dims,
        "lazy" if LAZY else "eager",
    )


def excerpt(text, limit=110):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def render_card(post, root):
    cover = post["images"][0] if post["images"] else {}
    caption = post["caption_ar"] or post["caption_en"]
    caption_dir = '' if post["caption_ar"] else ' dir="ltr" lang="en"'
    return """<article class="card">
  <a href="{root}post/{slug}.html">
    <div class="thumb">{img}</div>
    <div class="card-body">
      <time datetime="{iso}">{date}</time>
      <p{caption_dir}>{caption}</p>
    </div>
  </a>
</article>""".format(
        caption_dir=caption_dir,
        root=root,
        slug=post["slug"],
        img=image_tag(cover, root, excerpt(caption, 80)) or '<div class="thumb-empty"></div>',
        iso=iso(post["date"]),
        date=esc(ar_date(post["date"])),
        caption=esc(excerpt(caption)),
    )


def render_home(site, posts):
    latest = posts[:12]
    cards = "\n".join(render_card(post, "") for post in latest)
    body = """<section class="hero">
  <h1>{title_ar}</h1>
  <p class="lead">{tagline_ar}</p>
  <p class="lead-en" dir="ltr" lang="en">{tagline_en}</p>
</section>
<section class="grid">
{cards}
</section>
<p class="more"><a href="archive.html">كل المنشورات · <span dir="ltr" lang="en">all posts</span> ({count})</a></p>""".format(
        title_ar=esc(site["title_ar"]),
        tagline_ar=esc(site["tagline_ar"]),
        tagline_en=esc(site["tagline_en"]),
        cards=cards or '<p class="empty">لا توجد منشورات بعد.</p>',
        count=len(posts),
    )
    return page_shell(site, "", "", body, site["tagline_ar"])


def render_archive(site, posts):
    years = {}
    for post in posts:
        key = post["date"].year if post["date"] else 0
        years.setdefault(key, []).append(post)

    chunks = []
    for year in sorted(years, reverse=True):
        label = str(year) if year else "بدون تاريخ"
        rows = []
        for post in years[year]:
            caption = post["caption_ar"] or post["caption_en"]
            row_dir = "" if post["caption_ar"] else ' dir="ltr" lang="en"'
            rows.append(
                """<li>
  <a href="../post/{slug}.html">
    <time datetime="{iso}">{date}</time>
    <span class="row-text"{row_dir}>{caption}</span>
  </a>
</li>""".format(
                    slug=post["slug"],
                    iso=iso(post["date"]),
                    date=esc(ar_date(post["date"])),
                    caption=esc(excerpt(caption, 90)),
                    row_dir=row_dir,
                )
            )
        chunks.append(
            """<section class="year">
  <h2>{label}</h2>
  <ul class="rows">
{rows}
  </ul>
</section>""".format(label=esc(label), rows="\n".join(rows))
        )

    body = """<h1 class="page-title">الأرشيف <span class="page-title-en" dir="ltr" lang="en">archive</span></h1>
<p class="count">{count} منشور</p>
{chunks}""".format(
        count=len(posts), chunks="\n".join(chunks) or '<p class="empty">لا توجد منشورات بعد.</p>'
    )
    return page_shell(site, "../", "الأرشيف", body)


def render_post(site, post, prev_post, next_post):
    root = "../"
    gallery = "\n".join(
        '<figure class="shot">%s</figure>' % image_tag(image, root, excerpt(post["caption_ar"], 80))
        for image in post["images"]
    )
    caption_ar = (
        '<div class="caption" dir="rtl"><p>%s</p></div>' % esc(post["caption_ar"]).replace("\n", "<br>")
        if post["caption_ar"]
        else ""
    )
    caption_en = (
        '<div class="caption-en" dir="ltr" lang="en"><p>%s</p></div>'
        % esc(post["caption_en"]).replace("\n", "<br>")
        if post["caption_en"]
        else ""
    )
    permalink = (
        '<a class="origin" href="%s" target="_blank" rel="noopener">المنشور الأصلي · '
        '<span dir="ltr" lang="en">original post ↗</span></a>' % esc(post["permalink"])
        if post.get("permalink")
        else ""
    )

    nav = []
    if next_post:
        nav.append('<a class="prev" href="%s.html">→ الأحدث</a>' % next_post["slug"])
    if prev_post:
        nav.append('<a class="next" href="%s.html">الأقدم ←</a>' % prev_post["slug"])

    body = """<article class="post">
  <p class="post-date"><time datetime="{iso}">{date}</time></p>
  <div class="gallery">
{gallery}
  </div>
{caption_ar}
{caption_en}
  <p class="post-links">{permalink}</p>
  <nav class="post-nav">{nav}</nav>
</article>""".format(
        iso=iso(post["date"]),
        date=esc(ar_date(post["date"])),
        gallery=gallery or '<p class="empty">لا توجد صور.</p>',
        caption_ar=caption_ar,
        caption_en=caption_en,
        permalink=permalink,
        nav="".join(nav),
    )
    return page_shell(site, root, ar_date(post["date"]) or "منشور", body, excerpt(post["caption_ar"], 150))


# ---------------------------------------------------------------- main

def load_dataset(args):
    if args.data:
        with open(args.data, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        site = dict(DEFAULT_SITE)
        site.update(payload.get("site") or {})
        return site, payload.get("posts") or []

    html_files, json_files = find_export_files(args.source)
    raw = []
    for path in html_files:
        raw.extend(read_html_posts(path))
    if not raw:
        for path in json_files:
            raw.extend(read_json_posts(path))
    print("  found %d HTML page(s), %d JSON file(s), %d post(s)" % (len(html_files), len(json_files), len(raw)))
    site = dict(DEFAULT_SITE)
    site["handle"] = args.handle or site["handle"]
    return site, raw


def main():
    parser = argparse.ArgumentParser(description="Build a static archive site from an Instagram export.")
    parser.add_argument("--source", help="Instagram export directory (HTML or JSON)")
    parser.add_argument("--data", help="normalized dataset JSON")
    parser.add_argument("--out", default="dist", help="output directory")
    parser.add_argument("--handle", default="", help="instagram handle shown in the footer")
    parser.add_argument("--no-lazy", action="store_true", help="load every image eagerly (for screenshot builds)")
    parser.add_argument("--draft", action="store_true", help="mark every page as a draft: banner plus noindex")
    args = parser.parse_args()

    if not args.source and not args.data:
        parser.error("give --source or --data")

    global LAZY, DRAFT
    LAZY = not args.no_lazy
    DRAFT = args.draft

    site, raw_posts = load_dataset(args)
    out_dir = os.path.abspath(args.out)
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(os.path.join(out_dir, "assets"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "post"), exist_ok=True)

    posts = normalize(raw_posts, os.path.join(out_dir, "media"), "media")
    print("  normalizing %d post(s) with media" % len(posts))

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "style.css"), "r", encoding="utf-8") as fh:
        css = fh.read()
    with open(os.path.join(out_dir, "assets", "style.css"), "w", encoding="utf-8") as fh:
        fh.write(css)

    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(render_home(site, posts))
    with open(os.path.join(out_dir, "archive.html"), "w", encoding="utf-8") as fh:
        fh.write(render_archive(site, posts))

    for index, post in enumerate(posts):
        newer = posts[index - 1] if index > 0 else None
        older = posts[index + 1] if index + 1 < len(posts) else None
        try:
            markup = render_post(site, post, older, newer)
        except Exception as exc:
            print("  ! skipped page for %s: %s" % (post["slug"], exc), file=sys.stderr)
            continue
        with open(os.path.join(out_dir, "post", "%s.html" % post["slug"]), "w", encoding="utf-8") as fh:
            fh.write(markup)

    with open(os.path.join(out_dir, ".nojekyll"), "w", encoding="utf-8") as fh:
        fh.write("")

    print("  wrote %d post page(s) to %s" % (len(posts), out_dir))


if __name__ == "__main__":
    main()
