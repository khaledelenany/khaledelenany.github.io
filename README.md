# الأرشيف · The Archive

A static site for an Instagram archive. Plain HTML out, no framework, no build server: a
Python script turns the export into files, and GitHub Actions republishes them on every push.

## What it makes

- `index.html` — home page with the newest posts in a grid
- `archive.html` — every post, grouped by year, newest first
- `post/<date>-<shortcode>.html` — one page per post: all its images, the caption, the date,
  and a link back to the original Instagram post
- `assets/style.css` — one small stylesheet, no web fonts
- `media/<post>/` — the post images, copied next to the pages

Arabic is the primary language: the whole page is `dir="rtl"`, Arabic labels come first and
English labels sit next to them in smaller type. Captions are shown as written; if a post has
an English caption it appears below the Arabic one.

## Build it

```bash
python3 build.py --data data/sample-posts.json --out dist     # from a normalized dataset
python3 build.py --source export --out dist                   # from an Instagram export
python3 build.py --data data/sample-posts.json --out dist --no-lazy   # eager images, for screenshots
```

`build.py` uses only the Python standard library. Pillow is optional and only adds image
width/height attributes so the grid does not shift while images load.

## Use the real export

1. On Instagram: Settings → Your activity → Download your information. Choose **HTML**,
   and let it include posts.
2. Unzip it into this repo as `export/`. Any depth is fine; the builder finds every
   `posts*.html` under it.
3. Commit and push. The workflow rebuilds and redeploys.

The parser reads the export's post pages by structure, not by class names: it looks for links
to `instagram.com/p/…` or `/reel/…`, keeps everything in that post's block together (so
multi-image posts stay whole), pulls the date out of the block's text, and treats the rest as
the caption. Fields that are missing are skipped: no date, no caption, no original link, a
video instead of an image — the post still builds, and one bad post never stops the run.

If the HTML export is empty or absent it falls back to the JSON export (`posts*.json`),
including repairing the well-known UTF-8-decoded-as-Windows-1252 caption bug.

## Deploy

`.github/workflows/deploy.yml` builds the site and publishes it with GitHub Pages on every
push to `main`. In the repository settings, set Pages → Source to **GitHub Actions** once.

The site then lives at `https://<username>.github.io/` if the repository is named
`<username>.github.io`, otherwise at `https://<username>.github.io/<repo>/`. All links in the
site are relative, so both work.

## Files

```
build.py                     the generator
assets/style.css             the stylesheet
data/sample-posts.json       placeholder dataset used for the preview
sample-export/               a tiny mock Instagram HTML export, for testing the parser
.github/workflows/deploy.yml build + deploy on push
```

The captions in `data/sample-posts.json` are placeholders written to make the layout readable.
They are not real posts.
