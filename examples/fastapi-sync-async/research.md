# 查證筆記：FastAPI 的 def 與 async def

- [FastAPI 官方文件：Concurrency and async / await](https://fastapi.tiangolo.com/async/)：以漢堡店解釋併發。呼叫支援 `await` 的 I/O 時用 `async def`；同步阻塞 I/O 可放在同步路由 `def`，FastAPI 把路由交給執行緒池。路由內直接呼叫的同步工具函式則由呼叫者執行，不會自動卸載。兩種路由可以混用；只有輕量不阻塞邏輯也可以用 `async def`，不必硬塞 `await`。
- [FastAPI GitHub Discussions #8842](https://github.com/fastapi/fastapi/discussions/8842)：一個長任務阻塞的使用者提問。社群回覆列出 `async_will_block`、`sync_no_block`、`async_no_block`，以 `time.sleep` 或 `await asyncio.sleep` 比較。案例是教學對照，不代表效能跑分或整體社群共識。`time.sleep` 模擬同步等待，不代表 CPU 密集運算。
- [Starlette：Thread Pool](https://starlette.dev/threadpool/)：以 `anyio.to_thread.run_sync` 執行同步程式；預設限額為 40 個權杖，與 FastAPI 同步相依項等共用。不是整套服務的總 HTTP 併發上限，也不是建議盲目加大池。
- [Python asyncio：Executing code in thread or process pools](https://docs.python.org/3/library/asyncio-eventloop.html#asyncio.loop.run_in_executor)：文件把阻塞 I/O 和 CPU 密集工作分開示範；對後者可評估行程池。獨立工作程序、測量端到端成本是本集的實務建議。

腳本內的資料庫呼叫是示意 API。影片製作時使用與同目錄 `app.py` 類似的三路由範例，在本機用 HTTPX ASGITransport 驗證，從派送慢工作到 `/health` 回應的具體單次觀察為 0.053 秒（非同步等待）、0.058 秒（同步路由）、1.003 秒（非同步路由中阻塞）。這是行為測試，不是網路延遲或效能基準。驗證時以單一 worker 及輕量的非同步健康檢查避免多 worker 遮蔽同一事件迴圈的阻塞；客戶端應能同時送出兩個請求。
