#!/usr/bin/env python3
"""把 YouTube 自動字幕 (滾動式 VTT, 含逐字時間) 整理成乾淨的句子段落。

用法: vtt_to_segments.py input.vtt output.json [--max-words 22]
輸出 JSON: [{"i":1,"start":秒,"end":秒,"en":"..."}]
"""
import argparse
import html
import json
import re

TS = r"(?:(\d+):)?(\d{2}):(\d{2})\.(\d{3})"


def t2s(h, m, s, ms):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_words(path):
    """從帶 <c> 標記的行取出 (時間, 單字)。"""
    words = []
    text = open(path, encoding="utf-8").read()
    for block in text.split("\n\n"):
        m = re.search(TS + r" --> " + TS, block)
        if not m:
            continue
        start = t2s(*m.groups()[:4])
        for line in block[m.end():].splitlines()[1:]:
            if "<c>" not in line and not re.search(r"<\d+:\d+", line):
                continue
            # 第一個字在第一個時間標記之前，使用 cue 的起始時間
            parts = re.split(r"<((?:\d+:)?\d{2}:\d{2}\.\d{3})>", line)
            cur = start
            for k, p in enumerate(parts):
                if k % 2 == 1:
                    cur = t2s(*re.match(TS, p).groups())
                    continue
                w = html.unescape(re.sub(r"</?c>", "", p)).strip()
                if w:
                    for token in w.split():
                        words.append((cur, token))
    return words


def segment(words, max_words=22, max_dur=8.0):
    segs, cur = [], []
    for idx, (t, w) in enumerate(words):
        if w == ">>":  # 換人說話：強制斷句
            if cur:
                segs.append({"start": cur[0][0], "end": t, "en": " ".join(x[1] for x in cur)})
                cur = []
            continue
        cur.append((t, w))
        nxt = words[idx + 1][0] if idx + 1 < len(words) else t + 1.5
        dur = nxt - cur[0][0]
        end_sentence = re.search(r"[.?!]$", w) and len(cur) >= 4
        soft = re.search(r"[,;:]$", w) and len(cur) >= 12
        gap = nxt - t > 1.2 and len(cur) >= 3
        if end_sentence or soft or gap or len(cur) >= max_words or dur >= max_dur:
            segs.append({"start": cur[0][0], "end": min(nxt, t + 3.0), "en": " ".join(x[1] for x in cur)})
            cur = []
    if cur:
        segs.append({"start": cur[0][0], "end": cur[-1][0] + 1.5, "en": " ".join(x[1] for x in cur)})
    for a, b in zip(segs, segs[1:]):
        b["start"] = max(b["start"], a["start"] + 0.1)
        a["end"] = min(a["end"], b["start"])
    for i, s in enumerate(segs, 1):
        s["i"] = i
        s["start"] = round(s["start"], 3)
        s["end"] = round(max(s["end"], s["start"] + 0.001), 3)
    return segs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src")
    parser.add_argument("dst")
    parser.add_argument("--max-words", type=int, default=22)
    args = parser.parse_args()
    if args.max_words < 1:
        parser.error("--max-words 必須大於 0")
    segs = segment(parse_words(args.src), max_words=args.max_words)
    if not segs:
        parser.error("找不到含逐字標記的字幕；此工具不支援一般 VTT")
    with open(args.dst, "w", encoding="utf-8") as output:
        json.dump(segs, output, ensure_ascii=False, indent=2)
    print(f"{len(segs)} segments -> {args.dst}")
