"""Linux failure drill in a disposable copy of the private staging bundle."""

import asyncio
import io
import json
import os
import signal
import sys
import tempfile
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic

import aiohttp

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "workbench"))
from agent import TASKS

BASE = "http://fable-mvp.fyi/api/"
GOOD = {"op": "check", "task": "capacity", "implementation": "capacity - used", "proof": "omega"}
LONG = {
    "op": "vending",
    "short": "hold",
    "events": ["coin 1", "buy 0", "coin 1", "jam 1", "cancel"] * 10,
}


def require(value, message):
    if not value:
        raise RuntimeError(message)


def descendants(pid):
    # Walk only the children of the launcher this test created.
    try:
        children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
    except FileNotFoundError:
        return
    for child in map(int, children):
        yield child
        yield from descendants(child)


async def interrupt(launcher, component):
    async with asyncio.timeout(6):
        while launcher.returncode is None:
            for pid in descendants(launcher.pid):
                proc = Path("/proc") / str(pid)
                try:
                    fd = os.pidfd_open(pid)
                except ProcessLookupError:
                    continue
                try:
                    if proc.stat().st_uid != os.getuid():
                        continue
                    if component == "antt":
                        match = (proc / "comm").read_text().strip() == component
                    else:
                        argv = (proc / "cmdline").read_bytes().split(b"\0")
                        match = os.fsencode(ROOT / "workbench" / component) in argv
                    if match and pid in descendants(launcher.pid):
                        signal.pidfd_send_signal(
                            fd, signal.SIGKILL if component == "antt" else signal.SIGTERM
                        )
                        print("Interrupted", component, flush=True)
                        return
                except (FileNotFoundError, ProcessLookupError):
                    pass
                finally:
                    os.close(fd)
            await asyncio.sleep(0.05)
    raise RuntimeError("No live test process")


@asynccontextmanager
async def instance(directory):
    started = monotonic()
    child = await asyncio.create_subprocess_exec(
        "/bin/bash",
        str(ROOT / "run-staging.sh"),
        str(directory),
        stdout=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    try:
        line = await asyncio.wait_for(child.stdout.readline(), 12)
        require(line.strip() == b"Private staging ready", "Launcher did not become ready")
        print("Socket ready after launch in", round(1000 * (monotonic() - started)), "ms")
        yield child
    finally:
        if child.returncode is None:
            child.terminate()
        try:
            await asyncio.wait_for(child.wait(), 8)
        except TimeoutError:
            os.killpg(child.pid, signal.SIGKILL)
            await child.wait()
            raise
        require(not list(directory.iterdir()), "Private socket or scratch directory left behind")


async def drill(directory):
    front = str(directory / "front.sock")
    async with aiohttp.ClientSession(
        connector=aiohttp.UnixConnector(path=front, force_close=True),
        timeout=aiohttp.ClientTimeout(total=38),
    ) as client:

        async def post(action, body, token=None):
            headers = {"Origin": "https://fable-mvp.fyi"}
            if token:
                headers["Authorization"] = "Bearer " + token
            async with client.post(BASE + action, headers=headers, json=body) as r:
                if r.content_type != "application/json":
                    return r.status, {}
                return r.status, await r.json()

        async def session():
            code, data = await post("session", {})
            require(code == 200, "Session unavailable")
            return data["token"]

        async def verified(token, job):
            code, data = await post("check", job, token)
            require(code == 200 and data["status"] == "verified", "Expected verified")
            print("PASS", job.get("task", job["op"]), data["elapsed_ms"], "ms", flush=True)
            return {"id": data["id"]}

        async def export(token, key):
            headers = {"Origin": "https://fable-mvp.fyi", "Authorization": "Bearer " + token}
            async with client.post(BASE + "export", headers=headers, json=key) as r:
                require(r.status == 200 and r.content_type == "application/zip", "Export unavailable")
                with zipfile.ZipFile(io.BytesIO(await r.read())) as archive:
                    require(json.loads(archive.read("example/request.json")) == GOOD, "Wrong export")
                    require(archive.read("example/model/Lib.antt"), "Missing model")
            print("PASS fresh export after restart")

        async def stale(old, key):
            require((await post("export", key, old))[0] == 401, "Previous session survived restart")
            fresh = await session()
            require((await post("draft", key, fresh))[0] == 404, "Old draft crossed sessions")
            require((await post("export", key, fresh))[0] == 404, "Old export crossed sessions")
            print("PASS stale session, draft and export refused", flush=True)
            return fresh

        async def interrupted(token):
            try:
                code, result = await post("check", LONG, token)
            except (aiohttp.ClientConnectionError, aiohttp.ClientPayloadError):
                return "disconnected"
            require(
                code in (502, 503) and result.get("status") in (None, "failed"),
                "Interrupted request received a verdict",
            )
            return str(code)

        async with instance(directory) as first:
            token = await session()
            key = await verified(token, GOOD)
            pending = asyncio.create_task(interrupted(token))
            await interrupt(first, "antt")
            require(await pending == "503", "Checker crash was not reported as unavailable")
            await verified(token, GOOD)
            print("PASS checker crash gave no verdict and next job ran", flush=True)
            active = asyncio.create_task(interrupted(token))
            await asyncio.sleep(0.8)
            queued = asyncio.create_task(interrupted(token))
            await asyncio.sleep(0.25)
            require(not active.done() and not queued.done(), "Expected two outstanding requests")
            await interrupt(first, "worker.py")
            print("Active and waiting requests", await active, await queued, flush=True)
            await asyncio.wait_for(first.wait(), 8)

        try:
            await post("session", {})
        except aiohttp.ClientConnectionError:
            print("PASS outage confirmed with socket closed", flush=True)
        else:
            raise RuntimeError("Socket still accepting requests")

        async with instance(directory) as second:
            new = await stale(token, key)
            new_key = await verified(new, GOOD)
            await interrupt(second, "staging.py")
            await asyncio.wait_for(second.wait(), 8)

        async with instance(directory):
            last = await stale(new, new_key)
            await export(last, await verified(last, GOOD))
            impl, proof = TASKS["ledger"].example
            await verified(
                last, {"op": "check", "task": "ledger", "implementation": impl, "proof": proof}
            )
            await verified(last, {"op": "retry", "requests": [{"id": 1, "side": 0, "cents": 2525}] * 2})
            await verified(last, LONG)

        async with instance(directory):
            await verified(await session(), GOOD)
        print("PASS full restart and final cleanup", flush=True)


if __name__ == "__main__":
    require(os.getuid() != 0, "Use an unprivileged test account")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="drill-") as tmp:
        asyncio.run(drill(Path(tmp)))
