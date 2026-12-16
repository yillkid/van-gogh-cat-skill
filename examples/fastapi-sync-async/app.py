"""Local teaching example. Do not deploy the intentionally blocking endpoint."""
import asyncio
import time

from fastapi import FastAPI

app = FastAPI()


@app.get('/sync')
def sync_wait():
    # FastAPI runs sync route handlers in a thread pool.
    time.sleep(1)
    return {'example': 'blocking wait in a worker thread'}


@app.get('/async')
async def async_wait():
    # An awaitable wait lets the event loop run other tasks.
    await asyncio.sleep(1)
    return {'example': 'cooperative wait on the event loop'}


@app.get('/blocking-async')
async def blocking_async_wait():
    # Intentionally wrong: blocks the loop of this worker.
    time.sleep(1)
    return {'example': 'blocking wait on the event loop'}
