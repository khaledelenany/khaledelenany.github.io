#!/usr/bin/env python3
"""Story video builder: one archive post -> one 1080x1920 8s Story video.

  build_story.py --image IMG --headline "..." --subline "..." --audio TRACK --out OUT.mp4
  build_story.py --video POST.mp4 --headline "..." --subline "..." --audio TRACK --out OUT.mp4
"""
import argparse, json, os, subprocess
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
SAFE_TOP, SAFE_BOTTOM = 250, 1620          # Instagram Story safe area
MAX_TEXT_W = 930
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"
GOLD = (214, 178, 94)


def wrap_rtl(draw, text, font, max_w, max_lines=3):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font, direction="rtl", language="ar") <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
        if len(lines) == max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def fit_headline(draw, text, max_w, max_lines=2, sizes=(104, 98, 92, 86, 80, 74, 68)):
    for s in sizes:
        f = ImageFont.truetype(FONT_BOLD, s)
        lines = wrap_rtl(draw, text, f, max_w, max_lines)
        if len(lines) <= max_lines and all(
            draw.textlength(l, font=f, direction="rtl", language="ar") <= max_w for l in lines
        ):
            return f, s, lines
    f = ImageFont.truetype(FONT_BOLD, sizes[-1])
    return f, sizes[-1], wrap_rtl(draw, text, f, max_w, max_lines)


def build_text_layer(headline, subline, path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    grad = Image.new("L", (1, H), 0)
    for y in range(H):
        grad.putpixel((0, y), int(238 * (1 - y / 780) ** 1.35) if y < 780 else 0)
    scrim = Image.new("RGBA", (W, H), (10, 11, 14, 255))
    scrim.putalpha(grad.resize((W, H)))
    img = Image.alpha_composite(img, scrim)

    d = ImageDraw.Draw(img)
    f, size, lines = fit_headline(d, headline, MAX_TEXT_W, max_lines=2)
    leading = int(size * 0.98)
    y = SAFE_TOP + 30
    bottom = y
    for line in lines:
        tw = d.textlength(line, font=f, direction="rtl", language="ar")
        x = (W - tw) / 2
        d.text((x + 3, y + 5), line, font=f, fill=(0, 0, 0, 150), direction="rtl", language="ar")
        d.text((x, y), line, font=f, fill=(255, 255, 255, 255), direction="rtl", language="ar")
        bottom = max(bottom, d.textbbox((x, y), line, font=f, direction="rtl", language="ar")[3])
        y += leading

    y = bottom + 26
    d.rounded_rectangle([W / 2 - 52, y, W / 2 + 52, y + 5], radius=3, fill=GOLD + (235,))
    y += 36
    if subline:
        f2 = ImageFont.truetype(FONT_REG, 40)
        tw = d.textlength(subline, font=f2, direction="rtl", language="ar")
        d.text(((W - tw) / 2 + 3, y + 3), subline, font=f2, fill=(0, 0, 0, 170), direction="rtl", language="ar")
        d.text(((W - tw) / 2, y), subline, font=f2, fill=(240, 240, 240, 250), direction="rtl", language="ar")
        y += 60
    img.save(path)
    return {"text_bottom": int(y), "headline_size": size, "headline_lines": lines}


def media_box_dims(iw, ih, text_bottom, gap=70):
    top = text_bottom + gap
    avail_h = SAFE_BOTTOM - top
    scale = min(940 / iw, avail_h / ih)
    w, h = int(iw * scale) // 2 * 2, int(ih * scale) // 2 * 2
    return (W - w) // 2, top + (avail_h - h) // 2, w, h


def media_box(img_path, text_bottom, gap=70):
    with Image.open(img_path) as im:
        iw, ih = im.size
    return media_box_dims(iw, ih, text_bottom, gap)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height:format=duration",
                          "-of", "json", path], capture_output=True, text=True).stdout
    d = json.loads(out)
    st = d["streams"][0]
    return int(st["width"]), int(st["height"]), float(d["format"]["duration"])


def pick_best_window(video, length=8.0, sample_fps=2, tmp="/tmp/_scene.txt"):
    """Start second of the liveliest steady `length`-second window (motion, no cuts)."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vf",
                    "fps=%d,scale=160:90,select='gte(scene,0)',metadata=print:file=%s" % (sample_fps, tmp),
                    "-an", "-f", "null", "-"], check=False)
    times, scores, t = [], [], None
    for line in open(tmp, errors="ignore"):
        line = line.strip()
        if line.startswith("frame:") and "pts_time:" in line:
            t = float(line.split("pts_time:")[1].split()[0])
        elif line.startswith("lavfi.scene_score=") and t is not None:
            times.append(t)
            scores.append(float(line.split("=")[1]))
    if not scores:
        return 0.0
    k = max(1, int(length * sample_fps))
    best, best_i = -1e9, 0
    first = next((i for i, t in enumerate(times) if t >= 0.5), 0)
    last = len(scores) - k - max(1, int(0.3 * sample_fps))
    for i in range(first, max(first + 1, last)):
        seg = scores[i:i + k]
        mean = sum(seg) / len(seg)
        var = (sum((x - mean) ** 2 for x in seg) / len(seg)) ** 0.5
        score = mean - 1.5 * var
        if score > best:
            best, best_i = score, i
    return round(times[best_i], 2)


AUDIO_CHAIN = ("[1:a]atrim=0:{d},asetpts=N/SR/TB,"
               "afade=t=in:st=0:d=0.4,afade=t=out:st={fo:.2f}:d=1.5,"
               "loudnorm=I=-16:TP=-1.5:LRA=9,aresample=48000[a]")


def _encode(cmd, out):
    subprocess.run(cmd, check=True)
    return out


def render(image, headline, subline, audio, out, duration=8.0, fps=30):
    """Story from a still photo: blurred fill, slow push-in, text at top."""
    tmp = out + ".overlay.png"
    meta = build_text_layer(headline, subline, tmp)
    x, y, w, h = media_box(image, meta["text_bottom"])
    frames = int(duration * fps)
    vf = (
        "[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
        "gblur=sigma=48,eq=brightness=-0.24:saturation=0.82[bg];"
        "[0:v]scale=%d:%d,zoompan=z='1+0.070*on/%d':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        "d=1:s=%dx%d:fps=%d[fg];"
        "[bg][fg]overlay=%d:%d[bgo];"
        "[2:v]fade=t=in:st=0.15:d=0.7:alpha=1[ov];"
        "[bgo][ov]overlay=0:0,format=yuv420p[v];"
    ) % (W, H, W, H, w, h, frames, w, h, fps, x, y) + AUDIO_CHAIN.format(d=duration, fo=duration - 1.5)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-loop", "1", "-i", image, "-i", audio, "-loop", "1", "-i", tmp,
           "-filter_complex", vf, "-map", "[v]", "-map", "[a]",
           "-t", str(duration), "-r", str(fps),
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out]
    _encode(cmd, out)
    os.remove(tmp)
    return {"out": out, "mode": "photo", "media_box": [x, y, w, h], **meta}


def render_video(video, headline, subline, audio, out, duration=8.0, fps=30):
    """Story from the post's own video: a real moving 8s segment, not a still.

    Tall sources (reels, 9:16) go full-bleed under the same text block; wider
    sources sit in the same card as photos so they are not cropped to pieces.
    """
    iw, ih, vdur = probe(video)
    tmp = out + ".overlay.png"
    meta = build_text_layer(headline, subline, tmp)
    tall = (ih / iw) > 1.2
    x, y, w, h = (0, 0, W, H) if tall else media_box_dims(iw, ih, meta["text_bottom"])
    start = 0.0 if vdur <= duration else pick_best_window(video, duration)
    loop = ["-stream_loop", "-1"] if vdur < duration else []
    if tall:
        layer = ("[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1[fg];"
                 "[2:v]fade=t=in:st=0.15:d=0.7:alpha=1[ov];"
                 "[fg][ov]overlay=0:0,format=yuv420p[v];") % (W, H, W, H)
    else:
        layer = (
            "[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
            "gblur=sigma=48,eq=brightness=-0.24:saturation=0.82[bg];"
            "[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1[fg];"
            "[bg][fg]overlay=%d:%d[bgo];"
            "[2:v]fade=t=in:st=0.15:d=0.7:alpha=1[ov];"
            "[bgo][ov]overlay=0:0,format=yuv420p[v];"
        ) % (W, H, W, H, w, h, w, h, x, y)
    vf = layer + AUDIO_CHAIN.format(d=duration, fo=duration - 1.5)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           *loop, "-ss", str(start), "-i", video, "-i", audio,
           "-loop", "1", "-i", tmp,
           "-filter_complex", vf, "-map", "[v]", "-map", "[a]",
           "-t", str(duration), "-r", str(fps),
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out]
    _encode(cmd, out)
    os.remove(tmp)
    return {"out": out, "mode": "video", "layout": "full_bleed" if tall else "card",
            "segment_start": start, "media_box": [x, y, w, h], **meta}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--image")
    g.add_argument("--video")
    p.add_argument("--headline", required=True)
    p.add_argument("--subline", default="")
    p.add_argument("--audio", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--duration", type=float, default=8.0)
    a = p.parse_args()
    fn = render_video if a.video else render
    src = a.video or a.image
    print(json.dumps(fn(src, a.headline, a.subline, a.audio, a.out, a.duration), ensure_ascii=False))
