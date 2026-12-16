#!/usr/bin/env python3
"""以合成素材離線測試影片、字幕與 YouTube metadata。"""
import argparse
import json
import math
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from unittest.mock import Mock

from PIL import Image

from youtube_status import verify

SCRIPTS = Path(__file__).resolve().parent


def run(tool, *args, cwd):
    return subprocess.check_output([sys.executable, SCRIPTS / tool, *args], cwd=cwd, text=True)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font-dir', type=lambda p: Path(p).expanduser().resolve())
    args = parser.parse_args()
    opts = ['--font-dir', args.font_dir] if args.font_dir else []
    with tempfile.TemporaryDirectory(prefix="van gogh: ") as tmp:
        root = Path(tmp)
        ep = root / "episode's smoke"
        ep.mkdir()
        (ep / 'script.txt').write_text('梵谷貓離線測試。\n這是一張測試圖片。\n', encoding='utf-8')
        (ep / 'slides.json').write_text(json.dumps({
            'brand': '梵谷貓', 'episode': 'SMOKE', 'source': '合成測試素材', 'sections': ['測試'],
            'slides': [{'type': 'title', 'title': '離線測試'},
                       {'type': 'shot', 'heading': '測試圖片', 'image': 'sample.png', 'items': ['中英 bilingual']}],
        }, ensure_ascii=False), encoding='utf-8')
        Image.new('RGB', (480, 270), (90, 120, 80)).save(ep / 'sample.png')
        for i in range(2):
            with wave.open(str(ep / f'line{i:02d}.wav'), 'wb') as wav:
                wav.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
                wav.writeframes(b''.join(struct.pack('<h', round((0.4 + 0.3 * math.sin(n / 2000)) *
                                                                 14000 * math.sin(n * math.tau / 120)))
                                         for n in range(6000)))
        print(run('build_explainer.py', ep, '--audio-dir', ep, *opts, cwd=root).strip())
        info = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-show_format',
                                                  '-of', 'json', ep / 'episode.mp4']))
        streams = {s['codec_type']: s for s in info['streams']}
        check(streams['video']['codec_name'] == 'h264' and streams['video']['width'] == 1920
              and streams['video']['height'] == 1080 and streams['audio']['codec_name'] == 'aac', 'MP4 規格不符')
        check(3.1 < float(info['format']['duration']) < 3.6, '影片時長不符')
        with Image.open(ep / 'thumbnail.png') as thumb:
            check(thumb.size == (1920, 1080), '縮圖尺寸不符')
            thumb.verify()
        check('梵谷貓離線測試' in (ep / 'episode.srt').read_text(encoding='utf-8'), '找不到導讀字幕')
        vtt = root / 'smoke.vtt'
        vtt.write_text('WEBVTT\n\ncue-1\n00:00.000 --> 00:02.000\nHello<00:00.500><c> cat.</c>\n', encoding='utf-8')
        run('vtt_to_segments.py', vtt, ep / 'segments.json', cwd=root)
        segs = json.loads((ep / 'segments.json').read_text(encoding='utf-8'))
        check(segs[0]['en'] == 'Hello cat.', 'VTT 未正確分段')
        (ep / 'chunks').mkdir()
        (ep / 'chunks/out_00.json').write_text('[{"i":1,"zh":"貓咪好。"}]', encoding='utf-8')
        run('build_bilingual_srt.py', ep, cwd=root)
        run('make_ass.py', ep, '1920', '1080', cwd=root)
        check('貓咪好。\nHello cat.' in (ep / f'{ep.name}.zh-TW.en.srt').read_text(encoding='utf-8'), '雙語 SRT 缺字')
        check((ep / 'bilingual.ass').read_text(encoding='utf-8').count('Dialogue:') == 2, '雙語 ASS 行數不符')
        meta = json.loads(run('youtube_upload.py', ep / 'episode.mp4', '--title', '梵谷貓測試',
                              '--token', root / 'nonexistent.json', '--dry-run', cwd=root))
        check(meta['metadata']['status']['privacyStatus'] == 'unlisted', 'YouTube 預設不是 unlisted')
        check('--client-secret' in run('youtube_auth.py', '--help', cwd=root), 'OAuth CLI 缺少設定選項')
    yt = Mock()
    request = yt.videos.return_value.list.return_value
    def status(processing, privacy='unlisted'):
        return {'items': [{'status': {'privacyStatus': privacy},
                           'processingDetails': {'processingStatus': processing}}]}

    request.execute.return_value = status('succeeded')
    verify(yt, 'smoke-id', 'unlisted', 0, 1)
    for response, expected in ((status('processing'), '尚未確認'),
                               (status('failed'), '未處理成功'),
                               (status('succeeded', 'private'), '可見性不符')):
        request.execute.return_value = response
        try:
            verify(yt, 'smoke-id', 'unlisted', 0, 1)
        except SystemExit as exc:
            check(expected in str(exc), '處理查核失敗原因不符')
        else:
            raise RuntimeError('處理查核不應成功')
    print('PASS: 離線影片、縮圖、字幕、OAuth CLI、上傳 dry-run 與模擬處理查核')


if __name__ == '__main__':
    main()
