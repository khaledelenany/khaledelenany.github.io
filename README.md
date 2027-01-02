# Capture state: khaledelenany.archive

Rescue branch for the archive rebuild. **Not published.** GitHub Pages serves `main` only; nothing here is served.

**Do not merge this into `main`. The site stays down until Aya has seen the finished build and said go.**

## Status as of 2 Jan 2027, 02:05 EET

- Grid: 1,881 tiles in `state/grid_full.json`. The account now reports **1,886** posts, so ~5 newer posts still need a grid re-scrape.
- Captured cleanly: **1,371** posts (`state/capture_posts.json.gz`, 10,091 photos across 1,209 photo posts, 162 videos as cover + link).
- Still to capture: **510** posts. Instagram returned HTTP 429 at 20:03 and 21:15 on 1 Jan, 00:22 on 2 Jan, and was still returning 429 on a post page at 01:47 on 2 Jan. Retry scheduled for 03:47.
- Images: **all 10,253 files for the 1,371 captured posts are back on the workspace volume** at `/workspace/ig/images/`, verified against `state/images-manifest.txt.gz` (no missing, no size mismatch, no file under 1 KB). The previous run's volume was not reachable from the new task, so they were re-fetched from the signed URLs inside `capture_posts.json`.
- **Signed image URLs expire 2027-01-05 23:38 EET (earliest) to 2027-01-06 08:01 EET (latest).** Any future run must re-download before then or re-capture from the posts.


## Account state on 2 Jan 2027 (read before attempting any sign-in)

Instagram will not let us capture. In order:

- The signed-in session (config-c) returned HTTP 429 on every post page at 01:47, 03:53 and 05:53 - more than five hours, with only three requests in that time. A signed-out session loads the same post page fine, but that only proves anonymous requests work; Aya also sees a block on her own phone, so the limit is on the account.
- A fresh sign-in (config-h) accepted the vault username and password and named the account correctly, then demanded two-step verification.
- **Seven second-factor attempts were rejected**: five authenticator codes (`895515`, `953661`, `899171`, `727776`, `712463`) and two single-use backup codes (`53440377`, `47292126`). All were entered on the correct screen - the backup codes on the page headed "Enter a backup code", confirmed twice. Every one returned "Code is invalid" / "Please check the security code and try again".
- Two of Aya's single-use backup codes were consumed. **Do not spend more.** Do not retry authenticator codes either.

Conclusion: the account's second factor is refusing everything while still accepting the password, which points at a restricted or flagged account rather than at us. The fix is on Aya's side - opening Instagram on her own phone, clearing any "confirm it is you" check, and letting her sign in there. Do not attempt more codes, and do not try config-r (partner route, off-limits here).

Once the account is healthy: probe ONE post page on config-c, then resume the 510-post capture at 6 seconds a page, stopping at the first 429.


## Honours links: do not rebuild them from grid positions

The decorations on the Honours page used to link to `post-NNNN.html`, where NNNN was the post's **ordinal position in the 1,881-tile grid**. That is wrong and will be wrong again: with only 1,371 posts built, every position above that count landed on a different post, so the 2020 Polish decoration pointed at a post about hotel health precautions and the 2025 Legion of Honour pointed at the Algerian culture minister and the Grand Egyptian Museum opening.

On 2 Jan 2027, at Aya's instruction, those links were removed entirely - the three decorations that carried one now show only their name and year, with no link and no placeholder. The entries that never had a link keep their "no post in the archive covers this yet" line.

When the capture is complete, do **not** re-enable them by position. Every post was captured from its own Instagram page and carries a permalink and shortcode that never move (`code` in `capture_posts.json`). Link each honour to its shortcode - `https://www.instagram.com/p/<code>/`, or a page keyed by the code - not to a count. Position-based links break every time a post is added, and a wrong honour link is exactly the silent, plausible-looking defect Aya has caught twice.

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
