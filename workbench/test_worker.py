import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import verification
import worker
import worker_sandbox

GOOD = dict(op="check", task="capacity", implementation="capacity - used", proof="omega")
RAW = json.dumps(GOOD).encode()
OK = {"status": "verified", "checked": 2}


class ProtocolTests(unittest.TestCase):
    def test_counterexample_boundary(self):
        case = dict(inputs=[8, 3], actual=9, expected=5)
        reply = dict(status="rejected", counterexample=case)
        for bad in (dict(case, inputs=[8, 4]), dict(case, inputs=[8, True]),
                    dict(case, actual=5), dict(case, expected=6), dict(case, actual=-1),
                    dict(case, actual=True), dict(case, actual=10**15), dict(case, source="secret")):
            with self.assertRaises(ValueError):
                worker.response(json.dumps(dict(reply, counterexample=bad)).encode(), GOOD)
        for bad in (dict(reply, status="open"), dict(reply, samples_passed=10),
                    dict(status="rejected", samples_passed=9), dict(reply, errors=[])):
            with self.assertRaises(ValueError):
                worker.response(json.dumps(bad).encode(), GOOD)
        ledger = dict(inputs=[5525, 9525, 5600], actual=[0, 15125, 1], expected=[5525, 9525, False])
        with self.assertRaises(ValueError):
            worker.response(json.dumps(dict(reply, counterexample=ledger)).encode(), dict(GOOD, task="ledger"))

    def test_fail_closed(self):
        for value in [[], None, {}, dict(GOOD, command="check"), dict(GOOD, task=[]),
                      dict(GOOD, implementation="a\nimport b"), dict(GOOD, proof="x"*257),
                      dict(op="retry", requests=[dict(id=1, side=True, cents=1)]),
                      dict(op="vending", short="hold", events=["coin 0"] * 51),
                      dict(op="vending", short="refund", events=["buy 4"])]:
            with self.assertRaises(ValueError):
                verification.parse(json.dumps(value).encode())
        for raw in [b'{"op":1,"op":1}', RAW + b" " * 4096, b'\xff', b'[' * 2048]:
            with self.assertRaises(ValueError):
                verification.parse(raw)

    def test_bad_reports(self):
        for value in [dict(OK, checked=True), dict(OK, checked=1), dict(OK, errors=["private path"])]:
            with self.assertRaises(ValueError):
                worker.response(json.dumps(value).encode(), GOOD)
        with patch("agent.invoke", side_effect=RuntimeError("private")):
            with patch("sys.stdin") as stdin:
                stdin.buffer.read.return_value = RAW
                self.assertEqual(verification.main(), {"status": "failed"})

    def test_controller_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for key, value in [("cpu.max", "50000 100000"), ("pids.max", "64"),
                               ("memory.max", "402653184"), ("memory.swap.max", "0")]:
                (root / key).write_text(value)
            worker_sandbox.check_limits(root)
            (root / "cpu.max").write_text("100000 100000")
            with self.assertRaises(RuntimeError):
                worker_sandbox.check_limits(root)
            (root / "cpu.max").write_text("50000 100000")
            (root / "memory.max").unlink()
            with self.assertRaises(FileNotFoundError):
                worker_sandbox.check_limits(root)


class QueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_admission_and_cancel(self):
        release = asyncio.Event()

        async def blocked(*args):
            await release.wait()
            return OK

        with patch.object(worker, "run_job", blocked):
            q = worker.Queue()
            jobs = [asyncio.create_task(q.submit(RAW)) for _ in range(2)]
            await asyncio.sleep(.02)
            self.assertEqual((await q.submit(RAW))["status"], "busy")
            jobs[1].cancel()
            await asyncio.gather(jobs[1], return_exceptions=True)
            with patch.object(worker, "WAIT_SECONDS", .01):
                self.assertEqual((await q.submit(RAW))["status"], "busy")
            release.set()
            rows = await asyncio.gather(*jobs, return_exceptions=True)
            self.assertEqual(sum(isinstance(row, dict) and row["status"] == "verified"
                                 for row in rows), 1)
            self.assertEqual(q.admitted, 0)

    async def test_crash_overflow_timeout(self):
        for code, expected in [("pass", "failed"), ("print('x'*90000)", "failed"),
                               ("print('[]')", "failed"), ("import time; time.sleep(10)", "timeout"),
                               ('print(\'{"status":"verified","checked":2}\'); exit(1)', "failed")]:
            with patch.object(worker, "scope", return_value=[sys.executable, "-c", code]), \
                    patch.object(worker, "JOB_SECONDS", .5):
                row = await worker.Queue().submit(RAW)
                self.assertEqual(row["status"], expected)

    async def test_socket_disconnect_and_shutdown(self):
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def blocked(*args):
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                stopped.set()

        with tempfile.TemporaryDirectory() as directory, patch.object(worker, "run_job", blocked):
            socket = Path(directory) / "jobs"
            stop = asyncio.Event()
            server = asyncio.create_task(worker.serve(socket, stop))
            for _ in range(100):
                if socket.exists():
                    break
                await asyncio.sleep(.01)
            for shutdown in (False, True):
                reader, writer = await asyncio.open_unix_connection(str(socket))
                started.clear()
                stopped.clear()
                writer.write(RAW + b"\n")
                await asyncio.wait_for(started.wait(), 2)
                if shutdown:
                    stop.set()
                else:
                    writer.close()
                await asyncio.wait_for(stopped.wait(), 2)
                writer.close()
                await writer.wait_closed()
            await asyncio.wait_for(server, 2)
            self.assertFalse(socket.exists())


if __name__ == "__main__":
    unittest.main()
