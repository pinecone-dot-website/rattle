"""Time real workbench requests under externally supplied limits. No server or AI needed."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import resource
import shutil
import statistics
import subprocess
import sys
import threading
import time

import agent
import factory
import retries


def exercise(name):
    if name == "playground":
        result = agent.check(agent.TASKS["capacity"], "capacity - used", "omega")
        return result["status"] == "verified"
    if name == "ledger":
        result = agent.transact(*agent.TASKS["ledger"].example, "transfer", "5525", "9525", "5600")
        return result == dict(balance="5525", other="9525", accepted=False)
    if name == "retry16":
        batch = [(1, 1, 5000), (2, 0, 2525), (1, 1, 5000), (2, 0, 2526)]
        batch += [(i, i % 2, i * 10) for i in range(3, 15)]
        result = retries.audit([dict(id=i, side=s, cents=c) for i, s, c in batch])
        return len(result["rows"]) == 16 and all(c["index"] is not None for c in result["controls"])
    if name == "bad-ledger":
        task = agent.TASKS["ledger"]
        result = agent.check(task, task.starter, task.example[1])
        return (result["status"] == "rejected" and task.name in result["checked"]
                and "correct" not in result["checked"] and bool(result["errors"]))
    choices = dict(stocked="leb 1 stock", funded="leb price credit", success=factory.SOLD,
                   jam=factory.REFUND, short=factory.KEEP, empty=factory.REFUND, proof="grind")
    if name == "bad-refund":
        choices["jam"] = "(0, stock, 0, 0)"
    source = factory.compile_candidate(factory.DEMO, choices)
    result = factory.verify(source)
    if name == "bad-refund":
        return not result["verified"] and "jammed" in result["failures"] and bool(result["errors"])
    history = ["coin 1", "buy 0", "coin 1", "jam 1", "cancel"] * 10
    return result["verified"] and factory.evaluate(factory.DEMO, source, history) == dict(
        credit=0, inserted=2000, returned=1850, earned=150, sold=2, stocks=[0, 1])


CASES = ("playground", "ledger", "retry16", "vending50", "bad-ledger", "bad-refund")


def measure(name, submitted):
    # A fresh Python worker gives each case its own child RSS high-water mark.
    start = time.monotonic()
    proc = subprocess.run([sys.executable, __file__, "--case", name], capture_output=True, text=True)
    end = time.monotonic()
    row = dict(case=name, wait_ms=round(1000 * (start - submitted)), ms=round(1000 * (end - start)))
    if proc.returncode:
        return dict(row, ok=False, error=proc.stderr[-500:] or f"Worker exit {proc.returncode}")
    return dict(row, **json.loads(proc.stdout))


def limits():
    membership = Path("/proc/self/cgroup")
    if not membership.exists():
        return {}
    for line in membership.read_text().splitlines():
        if line.startswith("0::"):
            group = Path("/sys/fs/cgroup") / line[3:].lstrip("/")
            return {key: (group / key).read_text().strip()
                    for key in ("cpu.max", "memory.max", "memory.swap.max", "memory.peak", "memory.events")
                    if (group / key).exists()}
    return {}


def benchmark(rounds):
    checker = Path(shutil.which(str(agent.CHECKER)) or agent.CHECKER)
    with checker.open("rb") as handle:
        digest = hashlib.sha256()
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    print(platform.machine(), platform.release(), digest.hexdigest())
    print("Limits", limits(), flush=True)
    passed = True
    summary = []
    for name in CASES:
        rows = [measure(name, time.monotonic()) for _ in range(rounds)]
        for row in rows:
            print(json.dumps(row), flush=True)
        passed &= all(row["ok"] for row in rows)
        summary.append((name, sum(r["ok"] for r in rows), statistics.median(r["ms"] for r in rows),
                        max(r["ms"] for r in rows), max(r.get("checker_mib", 0) for r in rows)))

    # Benchmark-only admission control. Submit eight together to a single worker.
    slots = threading.BoundedSemaphore(5)
    pending = []
    busy = 0
    with ThreadPoolExecutor(max_workers=1) as worker:
        submitted = time.monotonic()
        for name in ("retry16", "vending50", "ledger", "bad-ledger", "playground") + CASES[:3]:
            if not slots.acquire(blocking=False):
                busy += 1
                continue
            future = worker.submit(measure, name, submitted)
            future.add_done_callback(lambda _: slots.release())
            pending.append(future)
        burst = [future.result() for future in pending]
    print(json.dumps(dict(burst=burst, busy=busy)))
    print("case         passed  median_ms   max_ms  peak_checker_MiB")
    for name, count, median, maximum, peak in summary:
        print(f"{name:12} {count}/{rounds} {median:11g} {maximum:8} {peak:16.2f}")
    print("Burst passed", sum(row["ok"] for row in burst), "busy", busy,
          "max wait ms", max(row["wait_ms"] for row in burst),
          "last completion ms", max(row["wait_ms"] + row["ms"] for row in burst))
    print("Final cgroup", limits())
    return passed and busy == 3 and all(row["ok"] for row in burst)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--case", choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.case:
        ok = exercise(args.case)
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        print(json.dumps(dict(ok=ok, checker_mib=round(peak / (1048576 if sys.platform == "darwin" else 1024), 2))))
    elif args.rounds < 1:
        parser.error("rounds must be positive")
    else:
        sys.exit(0 if benchmark(args.rounds) else 1)
