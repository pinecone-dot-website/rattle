"""Run a bounded 15-minute private trial from the Droplet's SSH account."""

import argparse
import asyncio
import http.client
import io
import json
import math
import os
import socket
import ssl
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from time import monotonic

import aiohttp
from recovery import BASE, GOOD, LONG, TASKS, drill, require

SITES = (
    "fable-mvp.fyi",
    "owneroperators.online",
    "rack.and.pinecone.website",
    "tabs.pinecone.website",
    "signals.pinecone.website",
)
SERVICE = Path("/sys/fs/cgroup/system.slice/fable-staging.service")
FRONT = "/run/fable-staging/front.sock"
TLS = ssl.create_default_context()


def probe(site):
    # Resolve only to the local origin, retaining Host, SNI and certificate checks.
    client = http.client.HTTPSConnection(site, context=TLS, timeout=2)
    client._create_connection = lambda *a, **kw: socket.create_connection(("127.0.0.1", 443), timeout=2)
    try:
        start = monotonic()
        client.request("GET", "/", headers={"User-Agent": "Fable-origin-trial/2", "Connection": "close"})
        response = client.getresponse()
        require(response.status == 200 and response.read(1024 * 1024), f"{site} HTTP {response.status}")
        ms = round((monotonic() - start) * 1000, 2)
        require(ms < 1000, f"{site} slow response {ms} ms")
        return ms
    finally:
        client.close()


def resources(service):
    mem = dict(line.split()[:2] for line in Path("/proc/meminfo").read_text().splitlines())
    vm = dict(line.split() for line in Path("/proc/vmstat").read_text().splitlines())
    return (
        int(mem["MemAvailable:"]) // 1024,
        int(vm["pswpin"]),
        int(vm["pswpout"]),
        int((SERVICE / "memory.current").read_text()) if service else 0,
        (SERVICE / "memory.events").read_text() if service else "",
    )


def summary(label, samples):
    print(
        label,
        len(samples),
        "median/p95/max ms",
        [(round(median(c), 2), sorted(c)[math.ceil(0.95 * len(c)) - 1], max(c)) for c in zip(*samples)],
    )


async def monitor(name, count, period, readings, baseline=(), *, service=True):
    rows = []
    start = monotonic()
    try:
        for i in range(count):
            reading = resources(service)
            readings.append(reading)
            free, ins, outs, _, events = reading
            require(
                free >= 650
                and ins - readings[0][1] <= 256
                and outs == readings[0][2]
                and events == readings[0][4],
                f"Memory pressure {reading}",
            )
            row = [await asyncio.to_thread(probe, site) for site in SITES]
            for j, ms in enumerate(baseline):
                if rows and min(rows[-1][j], row[j]) > ms + 25:
                    raise RuntimeError(f"{SITES[j]} exceeded baseline + 25 ms twice")
            rows.append(row)
            await asyncio.sleep(start + (i + 1) * period - monotonic())
    finally:
        summary(name, rows)
    return [median(c) for c in zip(*rows)]


async def workload():
    impl, proof = TASKS["ledger"].example
    ledger = {"op": "check", "task": "ledger", "implementation": impl, "proof": proof}
    retry = {"op": "retry", "requests": [{"id": i, "side": i % 2, "cents": 50} for i in range(1, 17)]}
    async with aiohttp.ClientSession(
        connector=aiohttp.UnixConnector(path=FRONT, force_close=True),
        headers={"Origin": "https://fable-mvp.fyi"},
        timeout=aiohttp.ClientTimeout(total=35),
    ) as client:
        async with client.post(BASE + "session", json={}) as r:
            require(r.status == 200, "Session unavailable")
            client.headers["Authorization"] = "Bearer " + (await r.json())["token"]

        async def check(job, burst=False):
            t = monotonic()
            async with client.post(BASE + "check", json=job) as r:
                result = await r.json()
                ms = round((monotonic() - t) * 1000)
                print(
                    job.get("task", job["op"]),
                    r.status,
                    result["status"],
                    ms,
                    "ms wait",
                    result.get("wait_ms"),
                )
                if burst and r.status == 503 and result["status"] == "busy":
                    require(ms < 250, "Slow busy response")
                    return False
                require(r.status == 200 and result["status"] == "verified", "Unexpected verdict")
                if job == LONG:
                    require(result["state"]["returned"] == 1850, "Vending state")
                if job == retry:
                    require(result["rows"][-1][:2] == [12050, 3000], "Retry balances")
                return result

        start = monotonic()
        for slot in range(45):
            await asyncio.sleep(start + slot * 20 - monotonic())
            if slot == 6:
                async with asyncio.TaskGroup() as burst:
                    tasks = [burst.create_task(check(LONG, True)) for _ in range(8)]
                require(sum(bool(t.result()) for t in tasks) == 2, "Expected two admitted jobs")
            elif slot == 7:
                continue  # reserve two slots for the burst
            elif slot == 20:
                async with client.post(
                    BASE + "check", json=LONG, headers={"Accept": "application/x-ndjson"}
                ) as r:
                    require(
                        json.loads(await r.content.readline())["status"] == "submitted", "No progress"
                    )
                    await asyncio.sleep(0.7)
                    r.close()
                require((await check(GOOD))["wait_ms"] < 2000, "Slow cancellation")
                print("PASS disconnect")
            else:
                result = await check((GOOD, ledger, retry, LONG)[slot % 4])
                if slot == 44:
                    async with client.post(BASE + "export", json={"id": result["id"]}) as r:
                        require(r.status == 200, "Export unavailable")
                        with zipfile.ZipFile(io.BytesIO(await r.read())) as archive:
                            require(
                                json.loads(archive.read("example/request.json")) == GOOD,
                                "Export mismatch",
                            )
                    print("PASS fresh export")


async def main(recovery):
    require(os.getuid() != 0, "Use the SSH operator account")
    os.umask(0o077)
    readings = []
    print(SITES)
    try:
        baseline = await monitor("before", 12, 1.5, readings, service=not recovery)
        print("start", datetime.now(UTC))
        async with asyncio.TaskGroup() as group:
            if recovery:
                watch = group.create_task(monitor("during", 120, 1.5, readings, baseline, service=False))
                with tempfile.TemporaryDirectory(prefix="drill-") as tmp:
                    async with asyncio.timeout(150):
                        await drill(Path(tmp))
                watch.cancel()
            else:
                group.create_task(monitor("during", 180, 5, readings, baseline))
                group.create_task(workload())
        print("end", datetime.now(UTC))
        await monitor("after", 10, 1.5, readings, baseline, service=not recovery)
    finally:
        if readings:
            print(
                "minimum available MiB",
                min(r[0] for r in readings),
                "swap page deltas",
                [readings[-1][i] - readings[0][i] for i in (1, 2)],
            )
            if not recovery:
                print("maximum sampled service bytes", max(r[3] for r in readings))
    print("PASS recovery drill" if recovery else "PASS sustained trial")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--recovery", action="store_true", help="Monitor an isolated recovery drill instead"
    )
    asyncio.run(main(parser.parse_args().recovery))
