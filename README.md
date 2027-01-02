# Capture state: khaledelenany.archive

Rescue branch for the archive rebuild. **Not published.** GitHub Pages serves `main` only; nothing here is served.

**Do not merge this into `main`. The site stays down until Aya has seen the finished build and said go.**

## Status as of 2 Jan 2027, 02:05 EET

- Grid: 1,881 tiles in `state/grid_full.json`. The account now reports **1,886** posts, so ~5 newer posts still need a grid re-scrape.
- Captured cleanly: **1,371** posts (`state/capture_posts.json.gz`, 10,091 photos across 1,209 photo posts, 162 videos as cover + link).
- Still to capture: **510** posts. Instagram returned HTTP 429 at 20:03 and 21:15 on 1 Jan, 00:22 on 2 Jan, and was still returning 429 on a post page at 01:47 on 2 Jan. Retry scheduled for 03:47.
- Images: **all 10,253 files for the 1,371 captured posts are back on the workspace volume** at `/workspace/ig/images/`, verified against `state/images-manifest.txt.gz` (no missing, no size mismatch, no file under 1 KB). The previous run's volume was not reachable from the new task, so they were re-fetched from the signed URLs inside `capture_posts.json`.
- **Signed image URLs expire 2027-01-05 23:38 EET (earliest) to 2027-01-06 08:01 EET (latest).** Any future run must re-download before then or re-capture from the posts.

## What is in here

| Path | What it is |
| --- | --- |
| `state/records.tar.gz` | One JSON per captured post (`<code>.json`), plus `codes.txt` (1,881), `wall.txt` (1,007 gated posts), `todo.txt`, `grab.js` (in-page capture script). |
| `state/capture_posts.json.gz` | Built post list in profile order: code, url, date, video flag, cover, image URLs, parsed caption. |
| `state/grid_full.json` | Profile grid scrape: position, shortcode, date, alt text. |
| `state/caption_todo.txt` | 43 posts whose caption needs re-checking (26 with none, 17 unproven). Three of them also have no date and currently inherit the previous post's date in the build. |
| `state/counters.json` | Counts. |
| `scripts/build_capture.py` | Rebuilds `capture_posts.json` from the records. Reproduced the committed file byte-identically on 2 Jan. |
| `scripts/dl_capture.py` | Downloads photos and covers. |
| `scripts/build_site2.py` | Builds the site: Arabic root + `en/`, grid order, videos as cover + link. |
| `scripts/style.src.css` | The stylesheet the build reads. |

## Restoring on a fresh volume

1. Unpack `state/records.tar.gz` into `/workspace/ig/all/cur/`.
2. `state/grid_full.json` -> `/downloads/igexport/grid_full.json`; `scripts/style.src.css` -> `/downloads/igexport/style.src.css`.
3. Fonts: `scripts/style.src.css` references 20 files under `fonts/`. They are Google Fonts subsets and are reproducible: fetch `fonts.googleapis.com/css2?family=Cairo:wght@200..900&family=Tajawal:wght@200;300;400;500;700;800;900` and `family=Noto+Color+Emoji` with a Chrome UA, then save each woff2 as `cairo-<basename>`, `tajawal-<basename>` and `emoji-<NN>` into `/downloads/igexport/site/assets/fonts/`. The Cairo hashes match Google's exactly.
4. `python3 scripts/build_capture.py` then `python3 scripts/build_site2.py`.
5. Symlink `/downloads/igexport/site/media` -> `/workspace/ig/images` for local rendering (do not commit media to git; Pages size limits).
6. Render with `google-chrome --headless=new --screenshot`.

## Rules that came from Aya and must not be broken

- Never drop a photo. Every photo of every post, in the order it was published.
- Never cut a caption. If a caption cannot be established, leave it off rather than publish the wrong text.
- Profile-grid order, pinned posts first.
- Video posts stay as the cover image plus a link to the post.
- No explanatory or advertising sentences anywhere; only short literal labels.
- No image download feature, no timeline-by-months page, no share button.
- Nothing publishes until she has seen the build and said go.
