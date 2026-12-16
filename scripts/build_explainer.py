#!/usr/bin/env python3
"""梵谷貓「解說版」：投影片全螢幕 + 貓咪子母畫面（右下角）。

輸入（集數目錄）:
  script.txt   每行一句台詞，對應 slides.json 的一張投影片
  slides.json  {"brand","episode","source","sections":[...], "slides":[{type,...}]}
    type: title | bullets | image | layers | compare | equation | number | quote | shot | table
輸出: episode.mp4、episode.srt、thumbnail.png

用法: .venv/bin/python scripts/build_explainer.py path/to/episode
"""
import argparse
import asyncio
import json
import shutil
from functools import lru_cache
from pathlib import Path
import os
import re
import subprocess
import wave

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = os.path.join(ROOT, "assets", "cat")
W, H, FPS = 1920, 1080, 30
GAP = 0.45

# 配色：梵谷調色盤
NAVY = (22, 34, 64)
NAVY2 = (34, 52, 92)
CREAM = (248, 240, 222)
YELLOW = (244, 196, 64)
ORANGE = (226, 104, 44)
GREEN = (70, 120, 80)
INK = (34, 28, 24)
GREY = (150, 150, 160)

ap = argparse.ArgumentParser()
ap.add_argument("dir")
ap.add_argument("--font-dir", default=os.environ.get("VGC_FONT_DIR", "~/.local/share/fonts"))
ap.add_argument("--audio-dir", type=Path, help="使用自備配音 line00.wav、line01.wav⋯；不連網")
ap.add_argument("--tts-attempts", type=int, default=6)
ap.add_argument("--voice", default="zh-TW-YunJheNeural")
ap.add_argument("--rate", default="+6%")
ap.add_argument("--pitch", default="-6Hz")
args = ap.parse_args()
if args.tts_attempts < 1:
    ap.error("--tts-attempts 必須大於 0")
if not shutil.which("ffmpeg"):
    ap.error("找不到 ffmpeg；請先安裝並加入 PATH")
FD = Path(args.font_dir).expanduser().resolve()
fonts = {}
for key, weight in [("reg", "Regular"), ("bold", "Bold"), ("black", "Black")]:
    candidates = [FD / f"NotoSansTC-{weight}.{ext}" for ext in ("otf", "ttf")]
    fonts[key] = next((p for p in candidates if p.is_file()), None)
    if fonts[key] is None:
        ap.error(f"缺少 NotoSansTC-{weight}.otf/.ttf，請指定 --font-dir")
D = os.path.abspath(args.dir)
B = os.path.join(D, "build")
os.makedirs(os.path.join(B, "combo"), exist_ok=True)

lines = [l.strip() for l in open(os.path.join(D, "script.txt"), encoding="utf-8") if l.strip()]
meta = json.load(open(os.path.join(D, "slides.json"), encoding="utf-8"))
slides = meta["slides"]
if not lines or len(slides) != len(lines):
    ap.error(f"台詞 {len(lines)} 行，投影片 {len(slides)} 張；必須相同且非空")


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if r.returncode:
        raise SystemExit(r.stderr.decode(errors="replace")[-2000:])


@lru_cache(maxsize=64)
def F(size, w="reg"):
    return ImageFont.truetype(fonts[w], size)


# ---------------- 1. 配音 ----------------
async def tts(i, text):
    mp3 = os.path.join(B, f"line{i:02d}.mp3")
    cache_key = json.dumps([args.voice, args.rate, args.pitch, text], ensure_ascii=False)
    pending = mp3 + ".pending"
    if os.path.exists(mp3) and os.path.getsize(mp3) > 1000 and os.path.exists(mp3 + ".txt") \
            and open(mp3 + ".txt", encoding="utf-8").read() == cache_key:
        return mp3  # 快取：台詞沒變就不重做
    last = None
    for attempt in range(args.tts_attempts):
        # 部分連字號可能觸發 NoAudioReceived；每第三次改用空白重試。
        t = text if attempt % 3 != 2 else text.replace("-", " ")
        try:
            await edge_tts.Communicate(t, args.voice, rate=args.rate, pitch=args.pitch).save(pending)
            if os.path.getsize(pending) > 1000:
                os.replace(pending, mp3)
                open(mp3 + ".txt", "w", encoding="utf-8").write(cache_key)
                return mp3
        except Exception as e:  # noqa: BLE001
            last = e
        if attempt + 1 < args.tts_attempts:
            await asyncio.sleep(3 + (attempt % 5))
    raise SystemExit(f"TTS 失敗（第 {i} 句）: {last}")


async def all_tts():
    sem = asyncio.Semaphore(1)

    async def one(i, t):
        async with sem:
            return await tts(i, t)
    return await asyncio.gather(*(one(i, t) for i, t in enumerate(lines)))

if args.audio_dir:
    inputs = [args.audio_dir.resolve() / f"line{i:02d}.wav" for i in range(len(lines))]
    missing = [str(p) for p in inputs if not p.is_file()]
    if missing:
        ap.error("缺少本機配音: " + ", ".join(missing))
else:
    inputs = asyncio.run(all_tts())

SR = 24000
pcm = [np.zeros(int(SR * 0.5), dtype=np.int16)]
timeline, cues = [], []
t = 0.5
for i, source in enumerate(inputs):
    wav = os.path.join(B, f"decoded{i:02d}.wav")
    if Path(source).resolve() == Path(wav).resolve():
        ap.error("輸入音訊不可與產生的 build/decoded*.wav 相同")
    run(["ffmpeg", "-y", "-i", source, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", wav])
    with wave.open(wav) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    if not len(x):
        ap.error(f"空的配音: {source}")
    dur = len(x) / SR
    timeline.append((t, t + dur))
    parts = [p for p in re.split(r"(?<=[。？！，、；：])", lines[i]) if p.strip()]
    chunks, buf = [], ""
    for p in parts:
        if buf and len(buf) + len(p) > 20:
            chunks.append(buf)
            buf = p
        else:
            buf += p
    if buf:
        chunks.append(buf)
    tot = sum(len(c) for c in chunks)
    s = t
    for c in chunks:
        e = s + dur * len(c) / tot
        cues.append((s, e, c.strip().rstrip("，、；：。")))
        s = e
    pcm += [x, np.zeros(int(SR * GAP), dtype=np.int16)]
    t += dur + GAP
pcm.append(np.zeros(int(SR * 1.5), dtype=np.int16))
audio = np.concatenate(pcm)
total = len(audio) / SR
voice = os.path.join(B, "voice.wav")
with wave.open(voice, "wb") as w:
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR), w.writeframes(audio.astype("<i2", copy=False).tobytes())

# ---------------- 2. 嘴型 ----------------
spf = SR // FPS
nf = int(total * FPS)
rms = np.array([np.sqrt(np.mean(audio[k * spf:(k + 1) * spf].astype(float) ** 2) + 1e-9) for k in range(nf)])
ref = np.percentile(rms[rms > 50], 85) if (rms > 50).any() else 1
lv = np.convolve(np.clip(rms / ref, 0, 1), [0.25, 0.5, 0.25], mode="same")
mouth = np.where(lv > 0.55, 2, np.where(lv > 0.18, 1, 0))
for k in range(1, nf - 1):
    if mouth[k] != mouth[k - 1] and mouth[k] != mouth[k + 1]:
        mouth[k] = mouth[k - 1]
# 眨眼：沒有眨眼圖，改用貓咪框輕微上下浮動（呼吸感）
bob = (np.sin(np.arange(nf) / FPS * 2 * np.pi / 3.2) * 4).round().astype(int)

# ---------------- 3. 投影片繪製 ----------------
SAFE_R = W - 420  # 右下角留給貓
PX_CAT = W - 360 - 24 - 50  # 貓咪子母畫面左緣
BODY_TOP = 190


def text_w(d, s, f):
    b = d.textbbox((0, 0), s, font=f)
    return b[2] - b[0]


def wrap(d, s, f, maxw):
    out, cur = [], ""
    for ch in s:
        if text_w(d, cur + ch, f) > maxw and cur:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def base(slide):
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    # 細緻漸層
    for y in range(H):
        a = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(NAVY[c] * (1 - a) + NAVY2[c] * a) for c in range(3)))
    # 頂部進度條（章節）
    secs = meta["sections"]
    cur = slide.get("section", 0)
    x, y = 60, 34
    for k, s in enumerate(secs):
        f = F(24, "bold" if k == cur else "reg")
        tw = text_w(d, s, f)
        if k == cur:
            d.rounded_rectangle((x - 14, y - 8, x + tw + 14, y + 38), 20, fill=YELLOW)
            d.text((x, y - 2), s, font=f, fill=INK)
        else:
            d.text((x, y - 2), s, font=f, fill=(170, 180, 205) if k < cur else (110, 120, 150))
        x += tw + 50
        if k < len(secs) - 1:
            d.text((x - 36, y - 2), "›", font=F(24), fill=(110, 120, 150))
    d.text((W - 60 - text_w(d, f"{meta['brand']}  {meta['episode']}", F(22)), 38),
           f"{meta['brand']}  {meta['episode']}", font=F(22), fill=(150, 160, 190))
    d.line([(60, 100), (W - 60, 100)], fill=(60, 78, 120), width=2)
    d.text((60, H - 46), meta["source"], font=F(20), fill=(120, 132, 165))
    return im, d


def punch(d, s, y):
    f = F(46, "black")
    tw = text_w(d, s, f)
    x = 100
    d.rounded_rectangle((x - 30, y - 18, x + tw + 30, y + 70), 16, fill=ORANGE)
    d.text((x, y - 6), s, font=f, fill=CREAM)


def s_title(sl):
    im, d = base(sl)
    f = F(92, "black")
    lines_ = wrap(d, sl["title"], f, SAFE_R - 200)
    y = 330
    for l in lines_:
        d.text((120, y), l, font=f, fill=CREAM)
        y += 118
    d.rectangle((120, y + 10, 300, y + 18), fill=YELLOW)
    d.text((120, y + 50), sl.get("subtitle", ""), font=F(54, "bold"), fill=YELLOW)
    if sl.get("note"):
        d.text((120, y + 150), sl["note"], font=F(34), fill=(185, 195, 220))
    return im


def s_bullets(sl):
    im, d = base(sl)
    y = BODY_TOP
    if sl.get("tag"):
        f = F(28, "bold")
        tw = text_w(d, sl["tag"], f)
        d.rounded_rectangle((100, y, 100 + tw + 36, y + 50), 25, outline=YELLOW, width=3)
        d.text((118, y + 6), sl["tag"], font=f, fill=YELLOW)
        y += 80
    d.text((100, y), sl["heading"], font=F(72, "black"), fill=CREAM)
    y += 130
    for item in sl["items"]:
        d.ellipse((108, y + 22, 128, y + 42), fill=YELLOW)
        for k, l in enumerate(wrap(d, item, F(44), SAFE_R - 260)):
            d.text((160, y), l, font=F(44), fill=CREAM)
            y += 62
        y += 34
    if sl.get("punch"):
        punch(d, sl["punch"], min(max(y + 20, 700), 780))
    return im


def s_image(sl):
    im, d = base(sl)
    pic = Image.open(os.path.join(D, sl["image"])).convert("RGB")
    bw, bh = W - 200, H - 300
    r = min(bw / pic.width, bh / pic.height)
    pic = pic.resize((int(pic.width * r), int(pic.height * r)), Image.LANCZOS)
    px, py = (W - pic.width) // 2, 140
    d.rectangle((px - 12, py - 12, px + pic.width + 12, py + pic.height + 12), fill=(196, 160, 90))
    im.paste(pic, (px, py))
    f = F(64, "black")
    cap = sl["caption"]
    tw = text_w(d, cap, f)
    cx = (W - tw) // 2
    cy = py + pic.height - 140
    d.rounded_rectangle((cx - 40, cy - 20, cx + tw + 40, cy + 92), 18, fill=(22, 34, 64))
    d.text((cx, cy - 4), cap, font=f, fill=YELLOW)
    return im


def s_layers(sl):
    im, d = base(sl)
    hl = sl.get("highlight", 0)
    d.text((100, BODY_TOP - 10), sl["heading"], font=F(60, "black"), fill=CREAM)
    x0, x1 = 100, SAFE_R - 40
    y = BODY_TOP + 120
    for k, (a, b, c, desc) in enumerate(sl["layers"]):
        on = k == hl
        seen = k < hl
        h = 170
        fill = YELLOW if on else ((60, 80, 125) if seen else (40, 56, 94))
        d.rounded_rectangle((x0, y, x1, y + h), 22, fill=fill,
                            outline=CREAM if on else None, width=4 if on else 0)
        col = INK if on else (CREAM if seen else (120, 132, 165))
        d.text((x0 + 40, y + 22), f"第 {k + 1} 層", font=F(30, "bold"), fill=col)
        d.text((x0 + 40, y + 62), a, font=F(76, "black"), fill=col)
        d.text((x0 + 340, y + 34), f"{b}　→　{c}", font=F(44, "bold"), fill=col)
        if on or seen:
            d.text((x0 + 340, y + 100), desc, font=F(36), fill=col)
        y += h + 26
    return im


def s_compare(sl):
    im, d = base(sl)
    d.text((100, BODY_TOP), sl["heading"], font=F(72, "black"), fill=CREAM)
    y = BODY_TOP + 190
    maxw = SAFE_R - 560
    for k, (label, val) in enumerate(sl["bars"]):
        d.text((100, y + 18), label, font=F(42, "bold"), fill=CREAM)
        bw = int(maxw * val / sl["max"])
        col = YELLOW if k == 0 else (140, 170, 220)
        d.rounded_rectangle((470, y, 470 + bw, y + 100), 14, fill=col)
        d.text((490 + bw, y + 10), f"{val}", font=F(66, "black"), fill=col)
        y += 170
    if sl.get("note"):
        punch(d, sl["note"], y + 40)
    return im


def s_equation(sl):
    im, d = base(sl)
    d.text((100, BODY_TOP), sl["heading"], font=F(72, "black"), fill=CREAM)
    y = BODY_TOP + 200
    x = 100
    f = F(46, "black")
    for k, p in enumerate(sl["parts"]):
        tw = text_w(d, p, f)
        d.rounded_rectangle((x, y, x + tw + 60, y + 120), 20, fill=(52, 72, 118), outline=YELLOW, width=3)
        d.text((x + 30, y + 30), p, font=f, fill=CREAM)
        x += tw + 60
        sym = " + " if k < len(sl["parts"]) - 1 else " = "
        d.text((x + 14, y + 22), sym.strip(), font=F(64, "black"), fill=YELLOW)
        x += 80
    rf = F(50, "black")
    rw = text_w(d, sl["result"], rf)
    if x + rw + 60 > SAFE_R:
        x, y = 100, y + 170
        d.text((x, y + 22), "=", font=F(64, "black"), fill=YELLOW)
        x += 80
    d.rounded_rectangle((x, y, x + rw + 60, y + 120), 20, fill=YELLOW)
    d.text((x + 30, y + 28), sl["result"], font=rf, fill=INK)
    if sl.get("punch"):
        punch(d, sl["punch"], y + 230)
    return im


def s_quote(sl):
    """引述：深色終端機框 + 英文原文 + 中文翻譯。"""
    im, d = base(sl)
    d.text((100, BODY_TOP), sl["heading"], font=F(64, "black"), fill=CREAM)
    x0, y0, x1 = 100, BODY_TOP + 120, SAFE_R - 140
    rows = []
    for en, zh in sl["lines"]:
        rows.append((wrap(d, en, F(38, "bold"), x1 - x0 - 80), wrap(d, zh, F(34), x1 - x0 - 80)))
    hgt = sum(len(a) * 52 + len(b) * 46 + 34 for a, b in rows) + 40
    d.rounded_rectangle((x0, y0, x1, y0 + hgt), 18, fill=(12, 18, 30), outline=(70, 90, 130), width=2)
    for k, c in enumerate([(226, 104, 44), (244, 196, 64), (70, 160, 90)]):
        d.ellipse((x0 + 24 + k * 30, y0 - 34, x0 + 42 + k * 30, y0 - 16), fill=c)
    y = y0 + 26
    for a, b in rows:
        for l in a:
            d.text((x0 + 40, y), l, font=F(38, "bold"), fill=(140, 230, 160)); y += 52
        for l in b:
            d.text((x0 + 40, y), l, font=F(34), fill=(200, 205, 220)); y += 46
        y += 34
    if sl.get("punch"):
        punch(d, sl["punch"], min(y0 + hgt + 50, 860))
    return im


def s_shot(sl):
    """原片截圖（左）＋中文重點（右）；右下角避開貓；punch 放在截圖下方。"""
    im, d = base(sl)
    hy = BODY_TOP
    if sl.get("tag"):
        f = F(28, "bold")
        tw = text_w(d, sl["tag"], f)
        d.rounded_rectangle((100, hy - 6, 100 + tw + 36, hy + 44), 25, outline=YELLOW, width=3)
        d.text((118, hy), sl["tag"], font=f, fill=YELLOW)
        hy += 62
    d.text((100, hy), sl["heading"], font=F(58, "black"), fill=CREAM)
    pic = Image.open(os.path.join(D, sl["image"])).convert("RGB")
    top = hy + 96
    bw, bh = 920, 820 - top
    r = min(bw / pic.width, bh / pic.height)
    pic = pic.resize((int(pic.width * r), int(pic.height * r)), Image.LANCZOS)
    d.rectangle((100 - 8, top - 8, 100 + pic.width + 8, top + pic.height + 8), fill=(196, 160, 90))
    im.paste(pic, (100, top))
    x0 = 100 + pic.width + 50
    y = top
    fi = F(36)
    for item in sl.get("items", []):
        d.ellipse((x0, y + 17, x0 + 16, y + 33), fill=YELLOW)
        rest = item
        while rest:
            right = (W - 70) if y < 590 else (PX_CAT - 30)
            maxw = right - (x0 + 32)
            cut = len(rest)
            while cut > 1 and text_w(d, rest[:cut], fi) > maxw:
                cut -= 1
            d.text((x0 + 32, y), rest[:cut], font=fi, fill=CREAM)
            rest = rest[cut:]
            y += 50
        y += 20
    if sl.get("punch"):
        punch(d, sl["punch"], top + pic.height + 34)
    return im


def _cell_color(v):
    m = re.match(r"^(\d+)/(\d+)$", str(v))
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return (60, 140, 80) if a == b else ((178, 62, 52) if a == 0 else (196, 150, 40))


def s_table(sl):
    """表格：第一列是表頭；儲存格 a/b 會自動上色（全對綠、0 紅、其他黃）。"""
    im, d = base(sl)
    d.text((100, BODY_TOP), sl["heading"], font=F(64, "black"), fill=CREAM)
    rows = sl["rows"]
    ncol = len(rows[0])
    widths = sl.get("widths") or [1340 // ncol] * ncol
    fs = sl.get("font", 36)
    fh, fb = F(fs - 4, "bold"), F(fs)
    y = BODY_TOP + 120
    hl = sl.get("highlight", -1)
    for ri, row in enumerate(rows):
        f = fh if ri == 0 else fb
        cells = [wrap(d, str(c), f, w - 28) for c, w in zip(row, widths)]
        rh = max(len(c) for c in cells) * (fs + 14) + 26
        x = 100
        for ci, (c, w) in enumerate(zip(cells, widths)):
            col = _cell_color(row[ci]) if ri else None
            fill = col or ((52, 72, 118) if ri == 0 else (30, 44, 80))
            if ri == hl and not col:
                fill = (90, 76, 40)
            d.rectangle((x, y, x + w - 6, y + rh - 6), fill=fill)
            for k, l in enumerate(c):
                tc = YELLOW if ri == 0 else CREAM
                if col:
                    tx = x + (w - 6 - text_w(d, l, f)) // 2
                else:
                    tx = x + 14
                d.text((tx, y + 10 + k * (fs + 14)), l, font=f, fill=tc)
            x += w
        y += rh
    if sl.get("punch"):
        punch(d, sl["punch"], min(y + 40, 840))
    return im


def s_number(sl):
    im, d = base(sl)
    f = F(220, "black")
    d.text((100, 200), sl["number"], font=f, fill=YELLOW)
    nw = text_w(d, sl["number"], f)
    d.text((130 + nw, 330), sl["unit"], font=F(56, "bold"), fill=CREAM)
    nb = d.textbbox((100, 200), sl["number"], font=f)
    d.text((110, nb[3] + 30), sl["caption"], font=F(44), fill=(185, 195, 220))
    y = max(600, nb[3] + 130)
    for it in sl["items"]:
        d.text((110, y), it, font=F(60, "black"), fill=CREAM)
        d.line([(110, y + 44), (110 + text_w(d, it, F(60, "black")), y + 44)], fill=ORANGE, width=0)
        y += 100
    return im


RENDER = {"title": s_title, "bullets": s_bullets, "image": s_image, "layers": s_layers,
          "compare": s_compare, "equation": s_equation, "number": s_number, "quote": s_quote, "shot": s_shot, "table": s_table}
panels = [RENDER[s["type"]](s) for s in slides]

# ---------------- 4. 貓咪子母畫面 ----------------
PIP = 360
cat_frames = []
mask = Image.new("L", (PIP, PIP), 0)
ImageDraw.Draw(mask).ellipse((0, 0, PIP - 1, PIP - 1), fill=255)
for name in ("cat_mouth_closed", "cat_mouth_half", "cat_mouth_open"):
    src = Image.open(os.path.join(CAT, name + ".jpg")).convert("RGB")
    # 以臉為中心裁切
    face = src.resize((PIP, PIP), Image.LANCZOS)
    ring = Image.new("RGBA", (PIP + 24, PIP + 24), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.ellipse((0, 0, PIP + 23, PIP + 23), fill=(196, 160, 90, 255))
    rd.ellipse((5, 5, PIP + 18, PIP + 18), fill=(92, 62, 30, 255))
    ring.paste(face, (12, 12), mask)
    cat_frames.append(ring)
shadow = Image.new("RGBA", (PIP + 80, PIP + 80), (0, 0, 0, 0))
ImageDraw.Draw(shadow).ellipse((30, 40, PIP + 50, PIP + 60), fill=(0, 0, 0, 150))
shadow = shadow.filter(ImageFilter.GaussianBlur(16))
PX, PY = W - PIP - 24 - 50, H - PIP - 24 - 70


def slide_at(sec):
    idx = 0
    for k, (s, e) in enumerate(timeline):
        if sec >= s - GAP * 0.6:
            idx = k
    return idx


# 合成：每個 (slide, mouth, bob) 組合一張圖
seq = [(slide_at(k / FPS), int(mouth[k]), int(bob[k])) for k in range(nf)]
for key in set(seq):
    p, m, b = key
    im = panels[p].copy().convert("RGBA")
    im.alpha_composite(shadow, (PX - 28, PY - 28 + b))
    im.alpha_composite(cat_frames[m], (PX, PY + b))
    im.convert("RGB").save(os.path.join(B, "combo", f"{p:02d}_{m}_{b + 10:02d}.png"))

with open(os.path.join(B, "frames.txt"), "w") as f:
    k = 0
    while k < nf:
        j = k
        while j < nf and seq[j] == seq[k]:
            j += 1
        p, m, b = seq[k]
        f.write(f"file 'combo/{p:02d}_{m}_{b + 10:02d}.png'\nduration {(j - k) / FPS:.4f}\n")
        k = j
    p, m, b = seq[-1]
    f.write(f"file 'combo/{p:02d}_{m}_{b + 10:02d}.png'\n")


# ---------------- 5. 字幕與輸出 ----------------
def ts(x):
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


srt = os.path.join(D, "episode.srt")
with open(srt, "w", encoding="utf-8") as f:
    for n, (s, e, c) in enumerate(cues, 1):
        f.write(f"{n}\n{ts(s)} --> {ts(e)}\n{c}\n\n")

def ats(x):
    cs = int(round(x * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


ass = os.path.join(B, "subs.ass")
with open(ass, "w", encoding="utf-8") as f:
    f.write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: S,Noto Sans TC,52,&H00FFFFFF,&H00FFFFFF,&H00101020,&H00101020,1,0,0,0,100,100,1,0,1,4,0,2,60,{W - PX + 40},96,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""")
    for s_, e_, c in cues:
        c = c.translate(str.maketrans({chr(92): "＼", "{": "｛", "}": "｝"}))
        f.write(f"Dialogue: 0,{ats(s_)},{ats(e_)},S,,0,0,0,,{c}\n")

out = os.path.join(D, "episode.mp4")
# 使用固定的相對檔名，避免將使用者路徑插進 FFmpeg filtergraph。
font_stage = Path(B) / "fonts"
font_stage.mkdir(exist_ok=True)
for path in fonts.values():
    shutil.copyfile(path, font_stage / path.name)
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(B, "frames.txt"), "-i", voice,
     "-vf", f"fps={FPS},format=yuv420p,ass=subs.ass:fontsdir=fonts",
     "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage",
     "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out], cwd=B)

# 縮圖：標題頁 + 大貓頭
th = panels[0].copy().convert("RGBA")
big = Image.open(os.path.join(CAT, "cat_mouth_open.jpg")).convert("RGB")
m2 = Image.new("L", (620, 620), 0)
ImageDraw.Draw(m2).ellipse((0, 0, 619, 619), fill=255)
th.paste(big, (W - 680, H - 720), m2)
th.convert("RGB").save(os.path.join(D, "thumbnail.png"))
json.dump([{"slide": k, "start": round(s, 2), "end": round(e, 2)} for k, (s, e) in enumerate(timeline)],
          open(os.path.join(B, "timeline.json"), "w"), indent=0)
print(f"完成: {out}  {total:.1f} 秒, {len(lines)} 張投影片")
