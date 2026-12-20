"""Linux integration test. Runs the real queue and checker, without a public listener."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from agent import TASKS
import worker
import worker_sandbox


def require(value, message):
    if not value:
        raise RuntimeError(message)


def probe():
    # The untrusted request protocol never accepts commands. This test uses the
    # launcher's mount list directly to inspect the resulting namespaces.
    script = """
import os, socket, sys
from pathlib import Path
assert os.getuid() != 0 and 'FABLE_TEST_SECRET' not in os.environ
assert not Path('/home').exists() and not Path('/etc').exists()
assert {name for _, name in socket.if_nameindex()} <= {'lo'}
assert os.statvfs('/tmp').f_blocks * os.statvfs('/tmp').f_frsize <= 16777216
for item in ('/', '/lab/antt/lib', '/lab/workbench/agent.py'):
    assert os.statvfs(item).f_flag & os.ST_RDONLY, item
assert not Path('/tmp/marker').exists()
Path('/tmp/marker').write_text('private')
"""
    for _ in range(2):
        subprocess.run(worker_sandbox.command()[:-1] + ["-c", script], check=True, timeout=5,
                       env=dict(os.environ, FABLE_TEST_SECRET="must disappear"))
    print("PASS private mounts, scratch, UID, environment and network", flush=True)


async def trial(path):
    async def send(job, abort=False):
        start = time.monotonic()
        reader, writer = await asyncio.open_unix_connection(str(path))
        try:
            writer.write(json.dumps(job).encode() + b"\n")
            if abort:
                await asyncio.sleep(.7)
                return
            result = json.loads(await asyncio.wait_for(reader.readline(), 36))
            print(job.get("task", job["op"]), result["status"],
                  round(time.monotonic() - start, 3), "s, wait", result.get("wait_ms", "-"), "ms", flush=True)
            return result
        finally:
            writer.close()
            await writer.wait_closed()

    await scenarios(send)


async def scenarios(send):
    task = TASKS["ledger"]
    good = dict(op="check", task="capacity", implementation="capacity - used", proof="omega")
    ledger = dict(op="check", task="ledger", implementation=task.example[0], proof=task.example[1])
    retry = dict(op="retry", requests=[dict(id=i, side=i % 2, cents=50) for i in range(1, 17)])
    vending = dict(op="vending", short="hold", events=["coin 1", "buy 0", "coin 1", "jam 1", "cancel"] * 10)
    for job, expected in [(dict(good, source="forbidden"), "invalid"), (good, "verified"),
                          (dict(good, proof="?goal"), "open"), (ledger, "verified"),
                          (dict(ledger, implementation=task.starter), "rejected"),
                          (retry, "verified"), (vending, "verified")]:
        result = await send(job)
        require(result["status"] == expected, f"Expected {expected}, got {result['status']}")
        if expected == "rejected":
            require(result.get("counterexample") == dict(inputs=[5525, 9525, 5600],
                    actual=[0, 15125, True], expected=[5525, 9525, False]), "Ledger counterexample")
        if job == vending:
            require(result["state"]["returned"] == 1850, "Vending state")
        if job == retry:
            require(result["rows"][-1][:2] == [12050, 3000], "Retry state")
    await send(vending, abort=True)
    after = await send(good)
    require(after["status"] == "verified" and after["wait_ms"] < 2000, "Cancellation")
    print("PASS disconnect released the worker", flush=True)
    burst = await asyncio.gather(*(send(vending) for _ in range(8)))
    statuses = [r["status"] for r in burst]
    require(1 <= statuses.count("verified") <= 2 and statuses.count("busy") >= 6
            and set(statuses) == {"verified", "busy"}, "Unexpected overload result")
    print("PASS burst", statuses, flush=True)


async def check_cleanup(group):
    # The test broker is the only persistent process in this unique slice.
    for _ in range(100):
        if int((group / "pids.current").read_text()) == 1:
            return
        await asyncio.sleep(.02)
    raise RuntimeError("Sandbox processes survived shutdown")


async def main(run=trial):
    # Measure the broker, client and all transient scopes together. Each
    # individual scope still has to pass the production controller checks.
    if len(sys.argv) == 1:
        os.execv("/usr/bin/systemd-run", ["systemd-run", "--user", "--quiet", "--scope",
                 f"--slice=fabletrial{os.getpid()}.slice", sys.executable, "-u", sys.argv[0], "--trial"])
    path = next(line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines()
                if line.startswith("0::/"))
    group = (Path("/sys/fs/cgroup") / path.lstrip("/")).parent
    require(group.name.startswith("fabletrial") and group.name.endswith(".slice"), "Missing trial slice")
    def trial_scope():
        argv = worker_sandbox.scope()
        argv.insert(1, "--slice=" + group.name)
        return argv

    worker.scope = trial_scope
    probe()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "worker.sock"
        stop = asyncio.Event()
        server = asyncio.create_task(worker.serve(path, stop))
        try:
            while not path.exists() and not server.done():
                await asyncio.sleep(.01)
            if server.done():
                await server
            await run(path)
        finally:
            stop.set()
            await asyncio.wait_for(server, 4)
        require(not path.exists(), "Socket left behind")
        await check_cleanup(group)
        print("PASS shutdown, process and socket cleanup")
        if (group / "memory.peak").exists():
            print("Trial peak MiB", round(int((group / "memory.peak").read_text()) / 2**20, 2))
        print("Trial memory events", " ".join((group / "memory.events").read_text().split()))


if __name__ == "__main__":
    asyncio.run(main())
