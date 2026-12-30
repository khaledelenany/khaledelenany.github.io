#!/usr/bin/env python3
"""Batch Story-video runner for the Instagram archive export.

Reads the export the user downloads from Instagram (posts_1.json + media/),
never the account, and renders one 1080x1920 Story video per post.

  run_batch.py --export /path/to/instagram-export --audio TRACK.mp3 \
               --out /path/out --workers 4 [--limit N] [--dry-run]

Writes out/manifest.json (post file, date, headline, subline, video path) so the
posting step never has to guess which video belongs to which post.
"""
import argparse, json, os, re, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

import build_story

EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]")
PREFIX = re.compile(r"^\s*(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]+\s*)?KHALED\s*EL-?ENANY\s*\|", re.I)
HONORIFIC = re.compile(r"^(?:ال)?(?:دكتور|د\.|الدكتور|السيد|السيدة|سعادة|الأستاذ)\s+")
STOP_TAIL = ("في", "لدى", "مع", "من", "على", "خلال", "بشأن", "بحضور", "ضمن", "إلى", "عن", "عبر")
WEAK_OPEN = re.compile(r"^(?:المشاركة|المشاركه|مشاركة|حضور|المشاركةُ)\s+(?:في|فى)\s+")
NORMALIZE = (
    (r"دولة\s+الإمارات\s+العربية\s+المتحدة", "الإمارات"),
    (r"الإمارات\s+العربية\s+المتحدة", "الإمارات"),
    (r"جمهورية\s+مصر\s+العربية", "مصر"),
    (r"المملكة\s+العربية\s+السعودية", "السعودية"),
    (r"منظمة\s+الأمم\s+المتحدة\s+للتربية\s+والعلم\s+والثقافة", "اليونسكو"),
)
MAX_WORDS, MAX_CHARS = 7, 46


def fix_text(t):
    """Instagram exports JSON with latin-1 mojibake for Arabic."""
    try:
        return t.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return t


MARKERS = ("\U0001F4C5", "\U0001F4CD")  # 📅 📍


def clean_caption(cap):
    cap = fix_text(cap or "")
    lines = [EMOJI.sub("", l).strip() for l in cap.split("\n")]
    return [l for l in lines if l]


def split_caption(cap):
    """-> (headline_source, subline)"""
    raw_lines = [l.strip() for l in fix_text(cap or "").split("\n") if l.strip()]
    date, place, body = "", "", []
    for l in raw_lines:
        plain = EMOJI.sub("", l).strip(" :،-")
        if "\U0001F4C5" in l or re.match(r"^التاريخ", plain):
            date = plain
        elif "\U0001F4CD" in l or re.match(r"^المكان", plain):
            place = plain
        elif not plain.startswith("#") and plain:
            body.append(plain)
    if body:
        body[0] = PREFIX.sub("", body[0]).strip()
        body[0] = re.sub(r"\s*#\S+", "", body[0]).strip()
    city = ""
    if place:
        tail = re.split(r"\s*[–\-]\s*", place)[-1]
        city = re.split(r"\s*[،,]\s*", tail)[0].strip()
    sub = "، ".join([p for p in (city, date) if p])
    return (body[0] if body else ""), sub


def shorten(headline):
    """Punchy headline: 4-7 words, <=46 chars, no honorifics, no trailing place clause."""
    h = HONORIFIC.sub("", headline).strip()
    h = WEAK_OPEN.sub("", h)
    for pat, rep in NORMALIZE:
        h = re.sub(pat, rep, h)
    h = re.sub(r"\s*[|•]\s*", " ", h)
    h = re.sub(r"\s+", " ", h).strip(" .،:")
    words = h.split()
    while len(words) > MAX_WORDS or len(" ".join(words)) > MAX_CHARS:
        if len(words) <= 4:
            break
        # drop the trailing prepositional phrase first
        cut = None
        for i in range(len(words) - 1, 3, -1):
            if words[i] in STOP_TAIL:
                cut = i
                break
        if cut:
            words = words[:cut]
        else:
            # else cut at the last conjunction, if it leaves 4+ words
            conj = next((i for i in range(len(words) - 1, 3, -1) if words[i].startswith("و")), None)
            words = words[:conj] if conj else words[:-1]
    return " ".join(words).strip(" .،:")


def media_paths(export_root, post):
    out = []
    for m in post.get("media", []):
        uri = m.get("uri", "")
        p = os.path.join(export_root, uri)
        if os.path.exists(p):
            out.append(p)
    return out


def first_frame(video, dest):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", "1.5", "-i", video, "-frames:v", "1", dest], check=True)
    return dest


TRACKS = {
    "track_1_calm_podcast_bed": {
        "file": "story_track_1_calm_podcast_bed.mp3",
        "title": "Podcast Background",
        "author": "JonasBlakewood",
        "page": "https://pixabay.com/music/corporate-podcast-background-podcast-background-music-533852/",
        "license": "Pixabay Content License (free use, commercial use allowed, no attribution, no standalone resale)",
    },
}


def render_one(job):
    img, headline, subline, audio, out, duration = job
    try:
        if img.lower().endswith((".mp4", ".mov", ".m4v")):
            meta = build_story.render_video(img, headline, subline, audio, out, duration)
        else:
            meta = build_story.render(img, headline, subline, audio, out, duration)
        return {"ok": True, **meta}
    except Exception as e:
        return {"ok": False, "error": str(e), "out": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--duration", type=float, default=8.0)
    ap.add_argument("--track", default="track_1_calm_podcast_bed", help="key in TRACKS for licence provenance")
    ap.add_argument("--dry-run", action="store_true", help="print the headline rule output only")
    a = ap.parse_args()

    posts_json = None
    for root, _, files in os.walk(a.export):
        for f in files:
            if f in ("posts_1.json", "posts.json"):
                posts_json = os.path.join(root, f)
                break
        if posts_json:
            break
    if not posts_json:
        sys.exit("no posts_1.json found under %s" % a.export)

    posts = json.load(open(posts_json, encoding="utf-8"))
    if a.limit:
        posts = posts[: a.limit]
    os.makedirs(a.out, exist_ok=True)

    jobs, manifest = [], []
    for i, post in enumerate(posts):
        cap = post.get("title", "")
        headline, subline = split_caption(cap)
        headline = shorten(headline)
        media = media_paths(a.export, post)
        if not media or not headline:
            continue
        ts = post.get("creation_timestamp", 0)
        date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d") if ts else ""
        out = os.path.join(a.out, "%05d_%s.mp4" % (i, date))
        jobs.append((media[0], headline, subline, a.audio, out, a.duration))
        manifest.append({"index": i, "date": date, "headline": headline,
                         "subline": subline, "source_media": media[0], "video": out,
                         "kind": "video" if media[0].lower().endswith((".mp4", ".mov", ".m4v")) else "photo",
                         "audio_track": TRACKS[a.track], "caption": fix_text(cap)})

    if a.dry_run:
        print(json.dumps(manifest[:20], ensure_ascii=False, indent=1))
        print("posts:", len(manifest))
        return

    done = 0
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for res, man in zip(ex.map(render_one, jobs), manifest):
            man["rendered"] = res.get("ok", False)
            if res.get("ok") and res.get("mode") == "video":
                man["segment_start"] = res.get("segment_start")
            if not res.get("ok"):
                man["error"] = res.get("error")
            done += 1
            if done % 25 == 0:
                print("rendered %d/%d" % (done, len(jobs)), flush=True)

    json.dump(manifest, open(os.path.join(a.out, "manifest.json"), "w"), ensure_ascii=False, indent=1)
    ok = sum(1 for m in manifest if m.get("rendered"))
    print("done: %d/%d rendered -> %s" % (ok, len(manifest), os.path.join(a.out, "manifest.json")))


if __name__ == "__main__":
    main()
