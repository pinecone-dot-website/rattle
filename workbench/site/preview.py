"""Serve a staging Hugo build on loopback and relay only its API calls over an SSH Unix socket."""

import argparse
import asyncio
import os
import signal
from pathlib import Path

import aiohttp
from aiohttp import web

HOST = "127.0.0.1:18765"
REMOTE = "fable-mvp.fyi"


def create_app(root, socket):
    root = root.resolve(strict=True)
    if not (root / "experiments/playground/index.html").is_file():
        raise ValueError("Expected a built site directory")

    @web.middleware
    async def local(request, handler):
        if request.headers.getall("Host", []) != [HOST]:
            raise web.HTTPForbidden()
        return await handler(request)

    async def proxy(request):
        if request.headers.getall("Origin", []) != ["http://" + HOST] or request.query_string:
            raise web.HTTPForbidden()
        if request.content_type != "application/json" or "Content-Encoding" in request.headers:
            raise web.HTTPBadRequest()
        headers = {"Origin": "https://" + REMOTE, "Content-Type": "application/json"}
        for field in ("Accept", "Authorization"):
            if field in request.headers:
                headers[field] = request.headers[field]
        body = await request.read()
        stream = None
        try:
            async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=str(socket)),
                                             timeout=aiohttp.ClientTimeout(total=38)) as client:
                async with client.post("http://" + REMOTE + request.path,
                                       data=body, headers=headers, allow_redirects=False) as r:
                    stream = web.StreamResponse(status=r.status, headers={
                        "Content-Type": r.headers.get("Content-Type", "application/octet-stream"),
                        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
                    await stream.prepare(request)
                    async for chunk in r.content.iter_any():
                        await stream.write(chunk)
                    await stream.write_eof()
                    return stream
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
            if stream is not None:
                if request.transport:
                    request.transport.close()
                return stream
            return web.json_response({"status": "failed"}, status=503)

    async def static(request):
        path = (root / request.match_info["file"]).resolve()
        if path.is_dir():
            path = (path / "index.html").resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})

    app = web.Application(middlewares=[local], client_max_size=4097)
    for action in ("session", "check", "draft", "export"):
        app.router.add_post("/api/" + action, proxy)
    app.router.add_get("/{file:.*}", static)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("socket", type=Path)
    parser.add_argument("--tunnel-pid", type=int)
    args = parser.parse_args()
    app = create_app(args.root, args.socket)
    if args.tunnel_pid:
        async def monitor(app):
            async def watch():
                while True:
                    await asyncio.sleep(2)
                    try:
                        os.kill(args.tunnel_pid, 0)
                    except ProcessLookupError:
                        os.kill(os.getpid(), signal.SIGTERM)
                        return
            task = asyncio.create_task(watch())
            yield
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        app.cleanup_ctx.append(monitor)
    web.run_app(app, host="127.0.0.1", port=18765,
                handler_cancellation=True, access_log=None, auto_decompress=False)
