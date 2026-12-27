"""Single-worker local verification broker. Python 3.11+, Linux, systemd and Bubblewrap."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import signal
import stat
import sys
import time

import agent
import factory
import retries
from verification import MAX_REQUEST, MAX_RESPONSE, SAMPLES, expected, parse, unique_object
from worker_sandbox import scope

WAIT_SECONDS = 15
JOB_SECONDS = 22
TOTAL_SECONDS = 32


def diagnostic(data, key):
    """Validate sandbox evidence again at both the broker and HTTP boundary."""
    fields = set(data) - {"status", "message"}
    if not fields:
        return {}
    if data["status"] != "rejected" or key not in SAMPLES:
        raise ValueError
    if fields == {"samples_passed"}:
        count = data["samples_passed"]
        if type(count) is not int or count != len(SAMPLES[key]):
            raise ValueError
        return {"samples_passed": count}
    if fields != {"counterexample"}:
        raise ValueError
    case = data["counterexample"]
    if not isinstance(case, dict) or set(case) != {"inputs", "actual", "expected"}:
        raise ValueError
    inputs = case["inputs"]
    if (not isinstance(inputs, list) or any(type(n) is not int for n in inputs)
            or tuple(inputs) not in SAMPLES[key]):
        raise ValueError
    for value in (case["actual"], case["expected"]):
        if key == "ledger":
            if not isinstance(value, list) or len(value) != 3 or type(value[2]) is not bool:
                raise ValueError
            numbers = value[:2]
        elif key == "overflow":
            if not isinstance(value, list) or len(value) != 2:
                raise ValueError
            numbers = value
        else:
            numbers = [value]
        if any(type(n) is not int or not 0 <= n < 10**15 for n in numbers):
            raise ValueError
    if case["expected"] != expected(key, inputs) or case["actual"] == case["expected"]:
        raise ValueError
    return {"counterexample": case}


def response(raw, job):
    """Allow only the expected response for this request. Drop arbitrary diagnostics."""
    data = json.loads(raw.decode(), object_pairs_hook=unique_object)
    status = data["status"]
    if status in ("invalid", "failed", "timeout"):
        return dict(status=status)
    if job["op"] == "check" and status in ("open", "rejected"):
        message = ("Complete the remaining proof goals." if status == "open"
                   else "The checker could not prove the submitted rule.")
        return dict(status=status, message=message, **diagnostic(data, job["task"]))
    checked = data["checked"]
    if status != "verified" or type(checked) is not int or checked <= 0:
        raise ValueError
    result = dict(status=status, checked=checked)
    if job["op"] == "retry":
        rows = data["rows"]
        if (checked < len(retries.THEOREMS) or not isinstance(rows, list) or len(rows) != len(job["requests"])
                or any(not isinstance(row, list) or len(row) != 3 or
                       any(type(n) is not int or n < 0 for n in row) or
                       sum(row[:2]) != sum(retries.OPENING) or row[2] > 2 for row in rows)):
            raise ValueError
        result["rows"] = rows
    elif job["op"] == "vending":
        state = data["state"]
        keys = {"credit", "inserted", "returned", "earned", "sold"}
        products = factory.DEMO["products"]
        if (checked < len(factory.PROPERTIES) or not isinstance(state, dict) or set(state) != keys | {"stocks"}
                or not isinstance(state["stocks"], list) or len(state["stocks"]) != len(products)
                or any(type(n) is not int or n < 0 for n in [*(state[k] for k in keys), *state["stocks"]])
                or state["credit"] + state["returned"] + state["earned"] != state["inserted"]
                or sum(state["stocks"]) + state["sold"] != sum(p["stock"] for p in products)):
            raise ValueError
        result["state"] = state
    elif checked != len(agent.TASKS[job["task"]].helpers) + 2:
        raise ValueError
    if set(result) != set(data):
        raise ValueError
    return result


async def run_job(raw, job):
    # Keep credentials, the server socket and all other file descriptors out of the child.
    env = {k: os.environ[k] for k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "HOME") if k in os.environ}
    env["PATH"] = "/usr/bin:/bin"
    pipe = asyncio.subprocess.PIPE
    proc = await asyncio.create_subprocess_exec(
        *scope(), stdin=pipe, stdout=pipe, stderr=asyncio.subprocess.DEVNULL, env=env,
        limit=MAX_RESPONSE, start_new_session=True)
    try:
        proc.stdin.write(raw)
        proc.stdin.close()
        line = await proc.stdout.readuntil(b"\n")
        if len(line) > MAX_RESPONSE or await proc.stdout.read(1) or await proc.wait() != 0:
            return {"status": "failed"}
        return response(line, job)
    finally:
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            # Drain buffered data so asyncio can reap even an overlong response.
            while await proc.stdout.read(MAX_RESPONSE):
                pass
            await proc.wait()


class Queue:
    def __init__(self):
        self.slot = asyncio.Lock()
        self.admitted = 0

    async def submit(self, raw):
        start = time.monotonic()
        try:
            job = parse(raw)
        except ValueError:
            return {"status": "invalid"}
        if self.admitted >= 2:
            return {"status": "busy"}
        self.admitted += 1
        try:
            try:
                await asyncio.wait_for(self.slot.acquire(), WAIT_SECONDS)
            except TimeoutError:
                return {"status": "busy"}
            try:
                wait = time.monotonic() - start
                try:
                    async with asyncio.timeout(min(JOB_SECONDS, TOTAL_SECONDS - wait)):
                        result = await run_job(raw, job)
                except TimeoutError:
                    result = {"status": "timeout"}
                except (OSError, ValueError, TypeError, KeyError, EOFError, RecursionError,
                        asyncio.LimitOverrunError):
                    result = {"status": "failed"}
                return dict(result, wait_ms=round(wait * 1000),
                            elapsed_ms=round((time.monotonic() - start) * 1000))
            finally:
                self.slot.release()
        finally:
            self.admitted -= 1


async def handle(queue, reader, writer):
    """Exactly one line per connection. EOF or trailing data cancels pending work."""
    tasks = []
    try:
        raw = await asyncio.wait_for(reader.readuntil(b"\n"), 2)
        tasks = [asyncio.create_task(queue.submit(raw[:-1])), asyncio.create_task(reader.read(1))]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if tasks[1] in done:
            return
        writer.write(json.dumps(tasks[0].result()).encode() + b"\n")
        await asyncio.wait_for(writer.drain(), 1)
    except (asyncio.LimitOverrunError, TimeoutError):
        writer.write(b'{"status":"invalid"}\n')
    except (EOFError, ConnectionError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        writer.close()
        await asyncio.gather(*tasks, return_exceptions=True)


async def serve(path, stop):
    parent = path.parent.stat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid()
            or parent.st_mode & 0o077 or os.path.lexists(path)):
        raise ValueError("Use a new socket in a private directory owned by the worker.")
    queue = Queue()
    clients = {}

    def accept(reader, writer):
        if len(clients) >= 16:
            writer.write(b'{"status":"busy"}\n')
            writer.close()
            return
        task = asyncio.create_task(handle(queue, reader, writer))
        clients[task] = writer
        task.add_done_callback(clients.pop)

    server = await asyncio.start_unix_server(accept, path=str(path), limit=MAX_REQUEST, backlog=16)
    identity = path.lstat().st_ino
    try:
        # Cancel clients before wait_closed(), which also waits for open
        # connections on newer Python versions.
        await stop.wait()
    finally:
        server.close()
        for task, writer in list(clients.items()):
            # A cancelled handler may never enter its own finally block.
            writer.close()
            task.cancel()
        await asyncio.gather(*clients, return_exceptions=True)
        await server.wait_closed()
        if path.exists() and path.lstat().st_ino == identity:
            path.unlink()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "check"))
    parser.add_argument("socket", type=Path)
    args = parser.parse_args()
    if args.action == "check":
        raw = sys.stdin.buffer.readline(MAX_REQUEST + 2).removesuffix(b"\n")
        if len(raw) > MAX_REQUEST:
            sys.exit("Request too long")
        reader, writer = await asyncio.open_unix_connection(str(args.socket), limit=MAX_RESPONSE)
        try:
            writer.write(raw + b"\n")
            print((await asyncio.wait_for(reader.readuntil(b"\n"), TOTAL_SECONDS + 3)).decode().strip())
        finally:
            writer.close()
        return
    if sys.platform != "linux" or os.geteuid() == 0:
        sys.exit("Run as an unprivileged Linux user.")
    os.umask(0o077)
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await serve(args.socket, stop)


if __name__ == "__main__":
    asyncio.run(main())
