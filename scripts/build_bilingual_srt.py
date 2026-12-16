#!/usr/bin/env python3
"""合併 segments.json 與 chunks/out_*.json，產生中英對照 SRT。

用法: build_bilingual_srt.py <output/影片ID 目錄>
輸出: <ID>.zh-TW.en.srt（中上英下）與 <ID>.zh-TW.srt（純中文）
"""
import argparse
import glob
import json
import os
import sys


def ts(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main(d):
    vid = os.path.basename(os.path.abspath(d))
    segs = json.load(open(os.path.join(d, "segments.json"), encoding="utf-8"))
    zh = {}
    for f in sorted(glob.glob(os.path.join(d, "chunks", "out_*.json"))):
        for x in json.load(open(f, encoding="utf-8")):
            zh[x["i"]] = x["zh"].strip()
    missing = [s["i"] for s in segs if s["i"] not in zh]
    if missing:
        sys.exit(f"缺少翻譯: {missing[:20]}")
    bi, mono = [], []
    for n, s in enumerate(segs, 1):
        t = f"{ts(s['start'])} --> {ts(s['end'])}"
        bi.append(f"{n}\n{t}\n{zh[s['i']]}\n{s['en']}\n")
        mono.append(f"{n}\n{t}\n{zh[s['i']]}\n")
    open(os.path.join(d, f"{vid}.zh-TW.en.srt"), "w", encoding="utf-8").write("\n".join(bi))
    open(os.path.join(d, f"{vid}.zh-TW.srt"), "w", encoding="utf-8").write("\n".join(mono))
    print(f"{len(segs)} cues -> {vid}.zh-TW.en.srt, {vid}.zh-TW.srt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dir")
    main(parser.parse_args().dir)
