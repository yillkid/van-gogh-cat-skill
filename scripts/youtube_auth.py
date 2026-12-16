#!/usr/bin/env python3
"""在有瀏覽器的本機用 Google 電腦版應用程式 OAuth 授權。"""
import argparse
import os
import tempfile
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

CONFIG = Path(__file__).resolve().parents[1] / 'config'
SCOPES = ['https://www.googleapis.com/auth/youtube.upload',
          'https://www.googleapis.com/auth/youtube.readonly']


def token_path():
    return Path(os.environ.get('VGC_YOUTUBE_TOKEN', CONFIG / 'youtube_token.json')).expanduser()


def write_token(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as handle:
        handle.write(data)
    os.replace(handle.name, path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--client-secret', type=Path, default=Path(os.environ.get(
        'VGC_YOUTUBE_CLIENT_SECRET', CONFIG / 'client_secret.json')))
    p.add_argument('--token', type=Path, default=token_path())
    p.add_argument('--force', action='store_true', help='明確允許覆寫既有 token')
    a = p.parse_args()
    secret, token = a.client_secret.expanduser(), a.token.expanduser()
    if not secret.is_file():
        p.error('請提供 Google Cloud 下載的電腦版 OAuth 用戶端 JSON')
    if token.resolve() == secret.resolve():
        p.error('OAuth 用戶端檔與 token 輸出不得相同')
    if token.exists() and not a.force:
        p.error('token 已存在；需要重新授權才加 --force')
    flow = InstalledAppFlow.from_client_secrets_file(secret, scopes=SCOPES, autogenerate_code_verifier=True)
    credentials = flow.run_local_server(host='127.0.0.1', port=0, timeout_seconds=300,
                                        access_type='offline', prompt='consent')
    write_token(token, credentials.to_json())
    print('授權完成，token 已存至指定檔案。')


if __name__ == '__main__':
    main()
