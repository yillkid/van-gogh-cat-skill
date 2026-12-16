#!/usr/bin/env python3
"""上傳影片到 YouTube（預設 unlisted，請到 YouTube Studio 審核後再公開）。

用法:
  python scripts/youtube_upload.py video.mp4 --title "標題" [--desc-file desc.txt]
         [--tags a,b,c] [--privacy private|unlisted|public] [--thumb thumb.png]
"""
import argparse
import json
from pathlib import Path

from youtube_auth import token_path, write_token

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

p = argparse.ArgumentParser()
p.add_argument("video")
p.add_argument("--title", required=True)
p.add_argument("--desc-file")
p.add_argument("--tags", default="")
p.add_argument("--privacy", default="unlisted", choices=["private", "unlisted", "public"])
p.add_argument("--thumb")
p.add_argument("--token", type=Path, default=token_path())
p.add_argument("--dry-run", action="store_true", help="驗證檔案並列出 metadata，不讀 token、不連網")
p.add_argument("--category-id", default="28")
p.add_argument("--language", default="zh-TW")
p.add_argument("--made-for-kids", action="store_true")
a = p.parse_args()

for path in (a.video, a.desc_file, a.thumb):
    if path and not Path(path).is_file():
        p.error(f"找不到檔案: {path}")
if not a.title.strip() or len(a.title) > 100:
    p.error("標題須為 1–100 字元")

body = {
    "snippet": {
        "title": a.title,
        "description": open(a.desc_file, encoding="utf-8").read() if a.desc_file else "",
        "tags": [t for t in a.tags.split(",") if t],
        "categoryId": a.category_id,
        "defaultLanguage": a.language,
        "defaultAudioLanguage": a.language,
    },
    "status": {"privacyStatus": a.privacy, "selfDeclaredMadeForKids": a.made_for_kids},
}
if a.dry_run:
    print(json.dumps({"video": a.video, "thumbnail": a.thumb, "metadata": body}, ensure_ascii=False, indent=2))
    p.exit()

creds = Credentials.from_authorized_user_file(a.token.expanduser())
if not creds.valid:
    creds.refresh(Request())
    write_token(a.token.expanduser(), creds.to_json())
yt = build("youtube", "v3", credentials=creds)
req = yt.videos().insert(part="snippet,status", body=body,
                         media_body=MediaFileUpload(a.video, chunksize=8 * 1024 * 1024, resumable=True))
resp = None
while resp is None:
    status, resp = req.next_chunk(num_retries=3)
    if status:
        print(f"上傳中 {int(status.progress() * 100)}%")
vid = resp["id"]
print(f"完成: https://youtu.be/{vid}  (狀態: {resp['status']['privacyStatus']})")
if a.thumb:
    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(a.thumb)).execute()
        print("縮圖已設定")
    except Exception as e:  # 自訂縮圖需要頻道完成電話驗證
        print(f"縮圖設定失敗（頻道可能尚未驗證電話）: {e}")
