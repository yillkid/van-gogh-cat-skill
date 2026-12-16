# 梵谷貓導讀 Skill

把一個「我不懂這個」做成有來源、能在 YouTube 觀看的繁體中文導讀。這個 repo 包含 Agent Skill 與製片腳本，讓你用自己的環境從查資料、寫稿、做投影片一路到本機成片。上傳是選用功能，用你自己的 YouTube 帳號。

角色圖隨套件提供以便重現成片；這不代表授予角色圖的再散布或商用權。若要公開轉發本套件或用角色圖發布影片，請先確認你取得的授權範圍。

## 導入 Codex、Gemini 或 Claude

取得這個 repo 後，在 repo 根目錄執行下列其中一組指令。三套工具共用同一份 Skill，製片仍在 repo 根目錄執行。安裝後開新工作階段，不要把其他專案的憑證複製進來。

| 工具 | 專案內安裝位置 | 如何叫用 |
| --- | --- | --- |
| [Codex CLI](https://developers.openai.com/codex/skills) | `.agents/skills/van-gogh-cat/SKILL.md` | 在提示中寫 `$van-gogh-cat` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/van-gogh-cat/SKILL.md` | 用 `/skills list` 確認，再明確指定使用 `van-gogh-cat` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/van-gogh-cat/SKILL.md` | 用 `/van-gogh-cat` 呼叫 |

```sh
# 選一項：Codex / Gemini / Claude
skill_root=.agents/skills
# skill_root=.gemini/skills
# skill_root=.claude/skills
mkdir -p "$skill_root/van-gogh-cat"
cp SKILL.md "$skill_root/van-gogh-cat/SKILL.md"
```

請在同一個 repo 根目錄啟動對應的 CLI，讓它同時找到 Skill 和製片腳本。Gemini 的步驟適用於仍可使用 Gemini CLI 的帳號；若你的方案已轉用其他 CLI，請以該工具的 Skill 安裝文件為準。

## 本機製片與上傳

在 repo 根目錄建立 Python 3.11 虛擬環境，並安裝 FFmpeg（需支援 libass、libx264 與 AAC，且包含 `ffprobe`）。渲染器需要 Noto Sans TC 的 Regular、Bold、Black 三個字重（靜態 `.otf` 或 `.ttf`）；如果不在預設字型目錄，可對測試與渲染指令加上 `--font-dir`。

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/smoke_test.py
```

製片時，每個題目用一個目錄：`script.txt` 每個非空白行對應 `slides.json` 的一張投影片，`description.txt` 放影片說明與來源。配音服務需要網路；影片可先只輸出到本機。

```sh
python scripts/build_explainer.py path/to/episode --voice zh-TW-HsiaoChenNeural
```

字型不在系統預設位置時，可用 `--font-dir` 指定。若配音服務無法連線，或你要改用自己的聲音，可加 `--audio-dir path/to/wavs`，依講稿順序提供 `line00.wav`、`line01.wav` 等配音檔。渲染會在作品目錄產出 `episode.mp4`、`episode.srt` 和 `thumbnail.png`。想上傳時，請使用自己的 Google Cloud 專案啟用 YouTube Data API v3，建立桌面應用程式 OAuth 用戶端，再用本機瀏覽器授權。不要把用戶端 JSON 或 token 貼到聊天、放進 Git，或交給學生。上傳前以 `--dry-run` 預覽；正式上傳使用 `unlisted`，並在處理成功後才分享網址。`unlisted` 不會列在公開頻道頁面上，但任何拿到連結的人都能觀看。

```sh
python scripts/youtube_auth.py --client-secret /path/to/client.json --token config/youtube_token.json
python scripts/youtube_upload.py path/to/episode/episode.mp4 --title '我的導讀影片' --dry-run
```

確認預覽無誤後，去掉 `--dry-run`，可加上 `--desc-file path/to/episode/description.txt` 與 `--thumb path/to/episode/thumbnail.png`。用上傳結果中的影片 ID 確認處理狀態：

```sh
python scripts/youtube_status.py VIDEO_ID --privacy unlisted --wait 300
```

若等待逾時，稍後用同一個 ID 再查，不要重複上傳。

## 端到端範例：FastAPI 的 `def` 與 `async def`

把以下提示交給裝好 Skill 的工具：

> 用梵谷貓解釋 FastAPI 的 `def` 和 `async def` 何時該用。先讀官方文件，然後對比同步函式呼叫阻塞 I/O、非同步函式 `await` 非同步 I/O、以及 `async def` 中直接呼叫阻塞函式。不要把 `async` 說成自動加速。請整理來源、寫繁體中文講稿、規劃投影片與 YouTube 說明欄，再渲染成 MP4；先不要上傳。

[![影片縮圖：FastAPI 的 def 與 async def｜梵谷貓導讀](https://i.ytimg.com/vi/2ApVANMiXYA/hqdefault.jpg)](https://youtu.be/2ApVANMiXYA)

點縮圖或[到 YouTube 觀看示範影片](https://youtu.be/2ApVANMiXYA)（3 分 31 秒，不公開連結）。

想直接重製範例，不必重新生成講稿：

```sh
python scripts/build_explainer.py examples/fastapi-sync-async --voice zh-TW-HsiaoChenNeural
```

素材包含[講稿](examples/fastapi-sync-async/script.txt)、[投影片資料](examples/fastapi-sync-async/slides.json)、[影片說明](examples/fastapi-sync-async/description.txt)和[查證筆記](examples/fastapi-sync-async/research.md)。

也可獨立跑 [FastAPI 的三個路由範例](examples/fastapi-sync-async/app.py)：

```sh
python -m pip install fastapi uvicorn
python -m uvicorn --app-dir examples/fastapi-sync-async app:app
# 另一個終端機：並行打同一路由；分別換成 sync、async、blocking-async
for i in 1 2 3; do curl -s http://127.0.0.1:8000/async & done; wait
```

前兩種等待通常能重疊；故意寫錯的 `/blocking-async` 在同一個 worker 上會卡住事件迴圈。在單一 worker 的本機驗收中，每個路由同時送 3 個請求：`/sync` 約 1 秒、`/async` 約 1 秒、`/blocking-async` 約 3 秒。這是本機教學，不是效能基準，也不要部署故意阻塞的路由。參考 [FastAPI 的並行與 async / await 文件](https://fastapi.tiangolo.com/async/)。
