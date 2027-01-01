# Capture state: khaledelenany.archive

This branch holds a rescue copy of the work done on 1 January 2027 to rebuild the archive site from the Instagram profile grid. It is **not** published. GitHub Pages serves the `main` branch only; nothing on this branch is served or built.

**Do not merge this into `main`. Do not push anything from this branch to `main`. The site stays down until Aya has seen the finished build and said go.**

## Where the work stood

- Profile grid: 1,881 posts (tiles), captured to `state/grid_full.json` with position, shortcode, date and alt text.
- Captured cleanly, signed in, one page at a time: **1,371 posts**.
- Still to capture: **510 posts**. Instagram returned HTTP 429 at 20:03 and 21:15 on 1 Jan 2027, and again on the first attempt at 00:22 on 2 Jan. Capture stopped each time and Instagram was left alone after that.
- Photos captured: 10,091 across 1,209 photo posts. Video posts: 162, kept as cover image plus a link out to the post.

## What is in here

| Path | What it is |
| --- | --- |
| `state/records.tar.gz` | One JSON per captured post (`<code>.json`: `{code,url,video,cover,n,items,text}`), plus `codes.txt` (all 1,881 shortcodes), `wall.txt` (the 1,007 posts that first hit Instagram's logged-out wall), `todo.txt` (the 510 still to capture), and `grab.js` (the in-page capture script). |
| `state/capture_posts.json.gz` | The built post list: one entry per captured tile in profile order, with code, url, date, video flag, cover, image URLs and the parsed caption. |
| `state/grid_full.json` | The profile grid scrape. |
| `state/caption_todo.txt` | 43 posts whose caption needs re-checking: 26 have no caption (the page gave an account name or comment furniture), 17 have a caption that could not be matched to the Instagram export. |
| `state/counters.json` | The numbers above, in machine-readable form. |
| `scripts/grab.js` | Runs inside the signed-in post page; returns images whose rendered width is at least 400 px (related-post thumbnails are ~311 px), the video flag, `og:image` as cover, and the page text. |
| `scripts/build_capture.py` | Rebuilds `capture_posts.json` from the records. Rejects captions that are usernames, comments, like counts or UI furniture. |
| `scripts/dl_capture.py` | Downloads every photo and cover into the media folder, six at a time, skipping files already on disk. |
| `scripts/build_site2.py` | Builds the site from `capture_posts.json`: one entry per tile in grid order, videos as cover plus a link out, Arabic root and `en/` subtree, sections strip, dark mode, About and Honours pages. |
| `scripts/style.src.css` | The stylesheet the build reads (peach paper, navy, gold, dark mode on dark paper). |

## The images

The image files for every captured post are all downloaded: 10,253 photos and covers (every job for the 1,371 posts, none missing), 11,367 files on disk in total including earlier captures, about 900 MB, named `<code>_NN.jpg` and `<code>_cover.jpg`. They are **not** in this branch: too large for git. `state/images-manifest.txt.gz` lists every file with its size so a restore can be checked. They were saved to the persistent workspace volume at `/workspace/ig/images/` on 1 Jan 2027, and copies live at `/downloads/igexport/capture/`.

If those are gone, they can be re-fetched from the `items` and `cover` URLs in `capture_posts.json`, but those URLs are signed and expire. After they expire, the images have to be re-captured from the posts themselves.

## How a fresh agent restores this

1. Clone or fetch this branch and unpack `state/records.tar.gz` into a working folder, e.g. `/tmp/all/`.
2. Gunzip `state/capture_posts.json.gz` to the path `scripts/build_capture.py` expects, or rebuild it from the records with `python3 scripts/build_capture.py` (it reads the records folder and `grid_full.json`).
3. Run `python3 scripts/dl_capture.py` to fetch whatever images are missing; it skips files already present.
4. Build the site with `python3 scripts/build_site2.py`. It writes to a `site/` folder and reads `style.src.css`.
5. Resume the capture of the 510 posts in `todo.txt` on the signed-in browser: one page at a time, about 6 seconds apart, stop at the first 429, challenge or warning and wait two hours. Re-open the 43 codes in `caption_todo.txt` with a longer wait so the caption renders.

## Rules that came from Aya and must not be broken

- Never drop a photo. Every photo of every post, in the order it was published.
- Never cut a caption. If a caption cannot be established, leave it off rather than publish the wrong text.
- Profile-grid order, pinned posts first.
- Video posts stay as the cover image plus a link to the post.
- No explanatory or advertising sentences anywhere; only short literal labels.
- No image download feature, no timeline-by-months page, no share button.
- Nothing publishes until she has seen the build and said go.
