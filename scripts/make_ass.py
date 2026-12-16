#!/usr/bin/env python3
"""從 segments.json + chunks/out_*.json 產生中英雙語 ASS 字幕（中文大、英文小）。

用法: make_ass.py <output/影片ID 目錄> [影片寬 影片高]
輸出: <目錄>/bilingual.ass
"""
import argparse
import glob
import json
import os

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("dir")
parser.add_argument("width", type=int, nargs="?", default=1280)
parser.add_argument("height", type=int, nargs="?", default=720)
a = parser.parse_args()
d, W, H = a.dir, a.width, a.height
if min(W, H) < 1:
    parser.error("寬高必須大於 0")
zh_size = round(H * 0.058)
en_size = round(H * 0.036)
FONT = os.environ.get("SUB_FONT", "Noto Sans TC")

segs = json.load(open(os.path.join(d, "segments.json"), encoding="utf-8"))
zh = {}
for f in sorted(glob.glob(os.path.join(d, "chunks", "out_*.json"))):
    for x in json.load(open(f, encoding="utf-8")):
        zh[x["i"]] = x["zh"].strip()


def t(sec):
    cs = int(round(sec * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def esc(s):
    return s.replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", " ")


missing = [s["i"] for s in segs if s["i"] not in zh]
if missing:
    parser.error(f"缺少翻譯: {missing[:20]}")
if any(c in FONT for c in ",\r\n"):
    parser.error("SUB_FONT 不可包含逗號或換行")

head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ZH,{FONT},{zh_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,{max(2, zh_size // 14)},1,2,60,60,{round(H * 0.075)},1
Style: EN,{FONT},{en_size},&H00B4E6FF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{max(1, en_size // 14)},1,2,60,60,{round(H * 0.025)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
lines = []
for s in segs:
    a, b = t(s["start"]), t(s["end"])
    lines.append(f"Dialogue: 0,{a},{b},ZH,,0,0,0,,{esc(zh[s['i']])}")
    lines.append(f"Dialogue: 0,{a},{b},EN,,0,0,0,,{esc(s['en'])}")
out = os.path.join(d, "bilingual.ass")
open(out, "w", encoding="utf-8").write(head + "\n".join(lines) + "\n")
print(f"{len(segs)} cues -> {out}")
