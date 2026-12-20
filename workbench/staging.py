"""Private HTTP adapter for the sandbox broker. No direct checker calls or TCP listener."""

import argparse
import asyncio
from collections import deque
from dataclasses import dataclass, field
import io
import json
import os
from pathlib import Path
import secrets
import sys
import time
import zipfile

from aiohttp import web

import agent
import retries
from verification import MAX_REQUEST, MAX_RESPONSE, parse, unique_object, vending_model
import worker

HOST = "fable-mvp.fyi"
TTL = 900
MAX_SESSIONS = 64
SNAPSHOTS = 8
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
STREAM = "application/x-ndjson"
HERE = Path(__file__).resolve().parent


def reply(status, code=200, **fields):
    return web.json_response(dict(status=status, **fields), status=code, headers=HEADERS)


def allow(times, now, limit):
    while times and times[0] <= now - 60:
        times.popleft()
    if len(times) >= limit:
        return False
    times.append(now)
    return True


@dataclass
class Session:
    touched: float
    requests: deque = field(default_factory=deque)
    snapshots: dict = field(default_factory=dict)

    def save(self, raw, status):
        key = secrets.token_urlsafe(24)
        if len(self.snapshots) >= SNAPSHOTS:
            del self.snapshots[next(iter(self.snapshots))]
        self.snapshots[key] = (raw, status)
        return key


async def submit(path, raw):
    """The connection lifetime is the cancellation signal for the worker."""
    try:
        async with asyncio.timeout(worker.TOTAL_SECONDS + 2):
            reader, writer = await asyncio.open_unix_connection(str(path), limit=MAX_RESPONSE)
            try:
                writer.write(raw + b"\n")
                await writer.drain()
                line = await reader.readuntil(b"\n")
                data = json.loads(line, object_pairs_hook=unique_object)
                if data == {"status": "busy"}:
                    return data
                timings = {key: data.pop(key) for key in ("wait_ms", "elapsed_ms")}
                if any(type(n) is not int or n < 0 for n in timings.values()):
                    raise ValueError
                return dict(worker.response(json.dumps(data).encode(), parse(raw)), **timings)
            finally:
                writer.close()
    except TimeoutError:
        return {"status": "timeout"}
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OSError,
            EOFError, asyncio.LimitOverrunError):
        return {"status": "failed"}


def package(raw):
    """Build from the same immutable request and trusted templates as the fresh check."""
    job = parse(raw)
    project = dict(agent.PROJECT, mounts={"std": "../../antt/lib", "native": "../../antt/lib/native"})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if job["op"] == "check":
            source = agent.TASKS[job["task"]].source(job["implementation"], job["proof"])
        elif job["op"] == "retry":
            source = retries.SOURCE
            project["mounts"]["ledger"] = "../ledger"
            for name in ("Lib.antt", "antt-project.json"):
                archive.write(HERE / "ledger" / name, "example/ledger/" + name)
        else:
            spec, source = vending_model(job)
            archive.writestr("example/spec.json", json.dumps(spec, indent=2))
        archive.writestr("example/request.json", raw)
        archive.writestr("example/model/Lib.antt", source)
        archive.writestr("example/model/antt-project.json", json.dumps(project, indent=2))
        archive.writestr("example/README.txt", (
            "Use a clean Rattle checkout at 1539921e60a06c622d47e89701598a398fa4e5e3.\n"
            "Unzip at the checkout root, alongside antt/. From the root run\n"
            "(cd antt && cargo build --release --locked -p antt)\n"
            "antt/target/release/antt check --no-cache example/model/Lib.antt\n"
            "This checks the model. request.json records the exact inputs used for the run.\n"
            "A model proof does not verify the UI or a compiled executable.\n"))
    return buffer.getvalue()


def create_app(path):
    sessions = {}
    # The private Unix proxy has one shared client address. Never accept an
    # address from a request header. nginx also limits the actual peer.
    peers = {}

    async def dispatch(request):
        headers = request.headers
        if (headers.getall("Host", []) != [HOST] or headers.getall("Origin", []) != ["https://" + HOST]
                or request.query_string or len(headers.getall("Authorization", [])) > 1):
            return reply("forbidden", 403)
        now = time.monotonic()
        for key, session in list(sessions.items()):
            if now - session.touched >= TTL:
                del sessions[key]
        for key, times in list(peers.items()):
            if times[-1] <= now - 60:
                del peers[key]
        peer = request.remote or "local"
        if (peer not in peers and len(peers) >= 256) or not allow(peers.setdefault(peer, deque()), now, 60):
            return reply("rate_limited", 429)
        if (request.content_type != "application/json" or "Content-Encoding" in headers
                or request.content_length is None or not 0 < request.content_length <= MAX_REQUEST):
            return reply("invalid", 400)
        try:
            async with asyncio.timeout(3):
                body = await request.read()
            data = json.loads(body.decode(), object_pairs_hook=unique_object)
            if not isinstance(data, dict):
                raise ValueError
        except (TimeoutError, ValueError, RecursionError, web.HTTPRequestEntityTooLarge):
            return reply("invalid", 400)

        if request.path == "/api/session":
            if data or "Authorization" in headers:
                return reply("invalid", 400)
            if len(sessions) >= MAX_SESSIONS:
                return reply("busy", 503)
            token = secrets.token_urlsafe(32)
            sessions["Bearer " + token] = Session(now)
            return reply("ready", token=token, idle_seconds=TTL)

        session = sessions.get(headers.get("Authorization"))
        if session is None:
            return reply("expired", 401)
        if not allow(session.requests, now, 24):
            return reply("rate_limited", 429)
        session.touched = now
        if request.path == "/api/check":
            try:
                # A pretty-printed HTTP body must become exactly one broker frame.
                raw = json.dumps(parse(body), separators=(",", ":")).encode()
            except ValueError:
                return reply("invalid", 400)
            return await check(request, session, raw)

        if set(data) != {"id"} or not isinstance(data["id"], str):
            return reply("invalid", 400)
        saved = session.snapshots.get(data["id"])
        if saved is None:
            return reply("missing", 404)
        raw, status = saved
        if request.path == "/api/draft":
            return reply(status, job=parse(raw))
        if status != "verified":
            return reply("unverified", 409)
        result = await submit(path, raw)
        if result["status"] != "verified":
            return reply(result["status"], 503 if result["status"] in ("failed", "busy", "timeout") else 409)
        if session.snapshots.get(data["id"]) is not saved:
            return reply("missing", 404)
        return web.Response(body=package(raw), content_type="application/zip",
                            headers={**HEADERS, "Content-Disposition": 'attachment; filename="example.zip"'})

    async def check(request, session, raw):
        stream = None
        if request.headers.get("Accept") == STREAM:
            stream = web.StreamResponse(headers={**HEADERS, "Content-Type": STREAM, "X-Accel-Buffering": "no"})
            await stream.prepare(request)
            await stream.write(b'{"status":"submitted"}\n')
        task = asyncio.create_task(submit(path, raw))
        try:
            while stream is not None and not task.done():
                if not (await asyncio.wait([task], timeout=2))[0]:
                    await stream.write(b'{"status":"pending"}\n')
            result = await task
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        status = result["status"]
        if status in ("verified", "open", "rejected"):
            result["id"] = session.save(raw, status)
        if stream is not None:
            await stream.write(json.dumps(result).encode() + b"\n")
            await stream.write_eof()
            return stream
        code = {"failed": 503, "busy": 503, "timeout": 504, "invalid": 400}.get(status, 200)
        return web.json_response(result, status=code, headers=HEADERS)

    app = web.Application(client_max_size=MAX_REQUEST + 1)
    for route in ("session", "check", "draft", "export"):
        app.router.add_post("/api/" + route, dispatch)
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory.resolve()
    info = directory.stat()
    if os.geteuid() == 0 or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        sys.exit("Use a private directory owned by the unprivileged service user.")
    os.umask(0o077)
    path = directory / "api.sock"
    if os.path.lexists(path):
        sys.exit("Refusing to replace an existing socket.")
    web.run_app(create_app(directory / "worker.sock"), path=str(path), access_log=None,
                handler_cancellation=True, auto_decompress=False, backlog=16, shutdown_timeout=3)


if __name__ == "__main__":
    main()
