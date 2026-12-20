"""Linux end-to-end trial through a private nginx instance, API and real worker."""

import asyncio
from contextlib import asynccontextmanager
import io
import json
import os
from pathlib import Path
import sys
import time
import zipfile

import aiohttp

import check_worker
from check_worker import require

HERE = Path(__file__).resolve().parent
BASE = "http://fable-mvp.fyi/api/"


@asynccontextmanager
async def service(directory, socket, *args):
    process = await asyncio.create_subprocess_exec(*args, cwd=directory)
    try:
        async with asyncio.timeout(6):
            while not (directory / socket).is_socket():
                require(process.returncode is None, f"Could not start {socket}")
                await asyncio.sleep(0.025)
        yield
    finally:
        if process.returncode is None:
            process.terminate()
        try:
            await asyncio.wait_for(process.wait(), 5)
        except TimeoutError:
            process.kill()
            await process.wait()


async def exercise(client):
    async def session():
        async with client.post(BASE + "session", json={}) as r:
            require(r.status == 200, f"Session failed ({r.status})")
            return {"Authorization": "Bearer " + (await r.json())["token"]}

    auth = await session()
    other = await session()
    async with client.post(BASE + "check", headers={"Origin": "null"}, json={}) as r:
        require(r.status == 403, "Origin")
    async with client.post(
        BASE + "session", headers={"Host": "example.invalid"}, json={}
    ) as r:
        require(r.status == 403, "Host")
    print("PASS host and origin")
    snapshot = None

    async def send(job, abort=False):
        nonlocal snapshot
        start = time.monotonic()
        async with client.post(
            BASE + "check", json=job, headers=dict(auth, Accept="application/x-ndjson")
        ) as r:
            if r.status == 400:
                return await r.json()
            require(r.status == 200, f"HTTP {r.status}")
            first = json.loads(await r.content.readline())
            require(first["status"] == "submitted", "Progress")
            if abort:
                await asyncio.sleep(0.7)
                r.close()
                return
            rows = [json.loads(line) async for line in r.content]
            result = rows[-1]
            if job.get("task") == "capacity" and result["status"] == "verified":
                snapshot = {"id": result["id"]}
            print(
                job.get("task", job["op"]),
                result["status"],
                round(time.monotonic() - start, 3),
                "s, wait",
                result.get("wait_ms", "-"),
                "ms, heartbeats",
                len(rows) - 1,
                flush=True,
            )
            return result

    await check_worker.scenarios(send)
    require(snapshot is not None, "Missing snapshot")
    for route in ("draft", "export"):
        async with client.post(BASE + route, json=snapshot, headers=other) as r:
            require(r.status == 404, "Cross-session access")
    async with client.post(BASE + "export", json=snapshot, headers=auth) as r:
        require(
            r.status == 200 and r.content_type == "application/zip",
            "Recheck and download",
        )
        with zipfile.ZipFile(io.BytesIO(await r.read())) as archive:
            require(
                json.loads(archive.read("example/request.json"))["task"] == "capacity",
                "Snapshot",
            )
    print("PASS session isolation and fresh export")


async def trial(path):
    directory = path.parent
    async with (
        service(
            directory,
            "api.sock",
            sys.executable,
            "-B",
            str(HERE / "staging.py"),
            str(directory),
        ),
        service(
            directory,
            "front.sock",
            "/usr/sbin/nginx",
            "-p",
            str(directory) + "/",
            "-e",
            "stderr",
            "-c",
            str(HERE / "staging-nginx.conf"),
        ),
        aiohttp.ClientSession(
            connector=aiohttp.UnixConnector(path=str(directory / "front.sock")),
            headers={"Origin": "https://fable-mvp.fyi"},
            timeout=aiohttp.ClientTimeout(total=38),
        ) as client,
    ):
        await exercise(client)


if __name__ == "__main__":
    os.umask(0o077)
    asyncio.run(check_worker.main(trial))
