#!/usr/bin/env python3
"""查核已上傳影片的處理狀態與可見性；不會上傳或修改影片。"""
import argparse
import time
from pathlib import Path

import httplib2
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build

from youtube_auth import token_path, write_token


def verify(yt, video_id, expected_privacy, wait, interval):
    deadline = time.monotonic() + wait
    while True:
        items = yt.videos().list(part='status,processingDetails', id=video_id).execute().get('items', [])
        if not items:
            raise SystemExit('查無影片；請確認 ID 與 OAuth 所屬頻道。')
        video = items[0]
        privacy = video.get('status', {}).get('privacyStatus', 'unknown')
        upload = video.get('status', {}).get('uploadStatus', 'unknown')
        processing = video.get('processingDetails', {}).get('processingStatus', 'unknown')
        print(f'{video_id}: privacyStatus={privacy}, uploadStatus={upload}, processingStatus={processing}', flush=True)
        if privacy != expected_privacy:
            raise SystemExit(f'可見性不符（預期 {expected_privacy}）。')
        if processing == 'succeeded':
            return
        if processing in {'failed', 'terminated'} or upload in {'failed', 'rejected', 'deleted'}:
            raise SystemExit('影片未處理成功，請至 YouTube Studio 查詢。')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SystemExit('尚未確認處理成功；稍後重新執行查核，不需重傳。')
        time.sleep(min(remaining, interval))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('video_id', help='YouTube 影片 ID，不是網址')
    p.add_argument('--token', type=Path, default=token_path())
    p.add_argument('--privacy', default='unlisted', choices=['private', 'unlisted', 'public'])
    p.add_argument('--wait', type=int, default=300, help='輪詢秒數；0 表示只查一次')
    p.add_argument('--interval', type=int, default=10, help='查詢間隔秒數')
    a = p.parse_args()
    if a.wait < 0 or a.interval < 1:
        p.error('--wait 必須 ≥0，--interval 必須 ≥1')
    token = a.token.expanduser()
    creds = Credentials.from_authorized_user_file(token)
    if not creds.valid:
        request = Request()
        creds.refresh(lambda **kw: request(timeout=20, **kw))
        write_token(token, creds.to_json())
    with build('youtube', 'v3', http=AuthorizedHttp(creds, http=httplib2.Http(timeout=20))) as yt:
        verify(yt, a.video_id, a.privacy, a.wait, a.interval)


if __name__ == '__main__':
    main()
