import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import uvicorn
import uvicorn.loops.asyncio

# Monkey-patch uvicorn's asyncio loop factory so it uses SelectorEventLoop on Windows.
# The default factory explicitly returns ProactorEventLoop, which is incompatible with psycopg.
if sys.platform == "win32":
    uvicorn.loops.asyncio.asyncio_loop_factory = lambda use_subprocess=False: asyncio.SelectorEventLoop

if __name__ == "__main__":
    uvicorn.run("src.main:asgi_app", host="0.0.0.0", port=9553, reload=False)
