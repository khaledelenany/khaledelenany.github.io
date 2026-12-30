# Story video pipeline

Turns one archive post into one 1080x1920 vertical Story video: the post's own photo (or a real 8-second moving segment of the post's own video) on a blurred fill, a short Arabic headline and a date line at the top, and a calmer royalty-free news bed underneath.

Built and approved December 2026. Nothing here publishes to Instagram: it only produces files plus a manifest that says which video belongs to which post.

## Output spec

- 1080x1920, 30 fps, H.264 (CRF 20, yuv420p) + AAC 192k 48kHz, 8.0 seconds, ~1 MB per video.
- Text block starts at y=280 and the media never goes below y=1620, so Instagram's own top bar and bottom reply area never cover anything.
- Photos and wide video sit in a card over a blurred, darkened fill of themselves, with a slow push-in (1.00 to 1.07).
- Tall video (aspect above 1.2, i.e. reels) goes full-bleed 1080x1920 under the same text block and scrim. This is the approved layout.

## Requirements

- `ffmpeg` / `ffprobe` built with libx264, libfreetype, libharfbuzz (Arabic shaping) and libfribidi.
- Python 3 with Pillow built with libraqm (Pillow does Arabic shaping and bidi itself when raqm is present; do not pre-shape the text with arabic_reshaper or the letters come out mirrored).
- Fonts: `NotoSansArabic-Bold.ttf` and `NotoSansArabic-Regular.ttf` (Debian/Ubuntu package `fonts-noto-core`). Paths are at the top of `build_story.py`.

## Run it

One post, by hand:

```
python3 build_story.py --image post.jpg \
  --headline 'افتتاح المتحف المصري الكبير' --subline 'الجيزة، 1 نوفمبر 2025' \
  --audio story_track_1_calm_podcast_bed.mp3 --out out/01.mp4
```

Same for a video post with `--video post.mp4` instead of `--image`.

The whole export:

```
python3 run_batch.py --export /path/to/instagram-export --audio story_track_1_calm_podcast_bed.mp3 \
  --out /path/to/out --workers 4
```

`--export` is the folder Instagram's "Download your information" produces; the runner looks for `posts_1.json` anywhere under it and resolves each post's media by the relative `uri` in that JSON. `--dry-run` prints the derived headlines and dates without rendering. `--limit N` renders only the first N posts.

Cost measured on 4 vCPU: about 11 seconds of CPU per video, so ~1.4 hours for 1,782 posts on 4 workers.

## Headline rule (approved)

Applied to the caption only:

1. Take the caption's first line, strip the 🎙️ prefix and `KHALED EL-ENANY |`.
2. Normalise long names: دولة الإمارات العربية المتحدة → الإمارات, منظمة الأمم المتحدة للتربية والعلم والثقافة → اليونسكو, جمهورية مصر العربية → مصر, المملكة العربية السعودية → السعودية.
3. Drop weak openers (المشاركة في، مشاركة في، حضور) and honorifics (الدكتور، السيد، سعادة، الأستاذ).
4. Cap at 7 words and 46 characters. Over the cap, cut the trailing prepositional clause first (في، لدى، مع، من، على، خلال، بحضور، بشأن); if there is none, cut at the last `و...` conjunction, never below 4 words.
5. Date and place never enter the headline. They come from the 📅 and 📍 lines, reduced to city + date, e.g. `الجيزة، 1 نوفمبر 2025`.
6. Hashtags, emojis and body text are ignored.

Examples from the account: `المشاركة في افتتاح المتحف المصري الكبير` → `افتتاح المتحف المصري الكبير`; `وداع سفير دولة الإمارات العربية المتحدة لدى اليونسكو` → `وداع سفير الإمارات لدى اليونسكو`.

The rule reads the caption, so it cannot invent a number that is not there (a famous post may need `22 مومياء ملكية سارت في شوارع القاهرة` while the caption says nothing about 22). Hand-written headlines for the top posts belong in an overrides file keyed by post, checked before the rule runs. Not implemented yet.

Arabic rendering: Instagram's export writes Arabic as latin-1 mojibake inside the JSON; `run_batch.fix_text` re-decodes it. Keep that step or every headline comes out as garbage.

## Audio

Track: **Podcast Background** by JonasBlakewood.
Page: https://pixabay.com/music/corporate-podcast-background-podcast-background-music-533852/
Licence: Pixabay Content License - free use, commercial use allowed, no attribution required, cannot be resold or redistributed on a standalone basis. Layered under a video it is part of a new work, so it is covered.

Get it from the Pixabay page (the CDN link expires), trim 9 seconds from a steady passage, fade in 0.5s and out 1.4s, and normalise to -16 LUFS. The rendered videos are encoded at that level.

Two calmer alternatives that were considered and not chosen: "Cinematic Softness" by AtlasAudio (https://pixabay.com/music/meditationspiritual-cinematic-softness-511863/) and "Ambient orchestral background" by E Orchestral (https://pixabay.com/music/ambient-ambient-orchestral-background-614697/).

Do not use Instagram's in-app music library for these files: that licence covers music added inside the app, not music baked into a file we generate.

## Manifest format

`run_batch.py` writes `manifest.json` next to the videos, one entry per rendered post:

```json
{
 "index": 1,
 "date": "2021-04-02",
 "headline": "موكب المومياوات الملكية الذهبي",
 "subline": "ميدان التحرير، 3 أبريل 2021",
 "source_media": "/export/media/posts/20210403_x.mp4",
 "video": "/out/00001_2021-04-02.mp4",
 "kind": "video",
 "audio_track": {
   "file": "story_track_1_calm_podcast_bed.mp3",
   "title": "Podcast Background",
   "author": "JonasBlakewood",
   "page": "https://pixabay.com/music/corporate-podcast-background-podcast-background-music-533852/",
   "license": "Pixabay Content License (free use, commercial use allowed, no attribution, no standalone resale)"
 },
 "caption": "…original caption…",
 "rendered": true,
 "segment_start": 2.5
}
```

`kind` is `photo` or `video`. `segment_start` is the second of the source video the 8-second cut was taken from, so any clip can be re-cut. `date` comes from the export's `creation_timestamp` in UTC; the visible date in the video comes from the caption, which is the reliable one.

## Limits worth knowing

- Reels often carry their own burned-in captions or a channel bug. Check each one and, where the top of the frame is already busy, drop the headline to the bottom safe area or use a different frame; the runner cannot judge that.
- The video segment is chosen by frame-to-frame motion (sampled at 2 fps, highest steady motion, spikes penalised, never the first half second). It is a heuristic, not an editor.
- Publishing stays manual or in small supervised batches: Instagram treats scripted Story posting as bot behaviour, and the account holder's explicit yes is required before anything is posted.
