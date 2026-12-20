"""Run with the staging requirements installed. Uses real HTTP and broker sockets."""

import asyncio
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

try:
    import aiohttp
except ModuleNotFoundError:
    raise unittest.SkipTest("Install requirements-staging.txt to test the staging API")

from aiohttp import web
import agent
import staging
import worker
from test_worker import GOOD, OK

ORIGIN = {"Origin": "https://fable-mvp.fyi", "Host": "fable-mvp.fyi"}


class StagingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.stop = asyncio.Event()
        self.server = asyncio.create_task(worker.serve(root / "jobs", self.stop))
        while not (root / "jobs").exists():
            if self.server.done():
                await self.server
            await asyncio.sleep(.005)
        self.runner = web.AppRunner(staging.create_app(root / "jobs"), handler_cancellation=True,
                                    auto_decompress=False, access_log=None)
        await self.runner.setup()
        sock = str(root / "api")
        await web.UnixSite(self.runner, sock).start()
        self.client = aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=sock),
                                            headers=ORIGIN, timeout=aiohttp.ClientTimeout(total=5))
        self.auth = await self.session()

    async def asyncTearDown(self):
        await self.client.close()
        await self.runner.cleanup()
        self.stop.set()
        await asyncio.wait_for(self.server, 3)

    def post(self, route, data, auth=None):
        return self.client.post("http://localhost/api/" + route, json=data,
                                headers=self.auth if auth is None else auth)

    async def session(self):
        async with self.post("session", {}, {}) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            return {"Authorization": "Bearer " + (await response.json())["token"]}

    async def test_boundaries(self):
        for headers, code in [({}, 401), ({"Host": "invalid"}, 403), ({"Origin": "null"}, 403)]:
            async with self.post("check", GOOD, headers) as response:
                self.assertEqual(response.status, code)
        for body in [b'{"op":1,"op":2}', b" " * 4097, b'{"source":"arbitrary"}', b'null']:
            async with self.client.post("http://localhost/api/check", data=body,
                                        headers={**self.auth, "Content-Type": "application/json"}) as response:
                self.assertEqual(response.status, 400)
        with patch.object(worker, "run_job", return_value=OK) as job:
            async with self.post("check", GOOD) as response:
                self.assertEqual((await response.json())["status"], "verified")
            self.assertEqual(job.await_count, 1)

    async def test_snapshots_and_recheck(self):
        other = await self.session()
        with patch.object(worker, "run_job", return_value=OK) as job:
            async with self.post("check", GOOD) as response:
                key = {"id": (await response.json())["id"]}
            for route in ("draft", "export"):
                async with self.post(route, key, other) as response:
                    self.assertEqual(response.status, 404)
            async with self.post("export", dict(key, proof="refl")) as response:
                self.assertEqual(response.status, 400)
            async with self.post("draft", key) as response:
                self.assertEqual((await response.json())["job"], GOOD)
            async with self.post("export", key) as response:
                self.assertEqual(response.content_type, "application/zip")
                with zipfile.ZipFile(io.BytesIO(await response.read())) as archive:
                    self.assertEqual(json.loads(archive.read("example/request.json")), GOOD)
                    self.assertNotIn(b"/Users/", archive.read("example/model/antt-project.json"))
            self.assertEqual(job.await_count, 2)
            self.assertEqual(job.await_args_list[0], job.await_args_list[1])
            job.return_value = {"status": "failed"}
            async with self.post("export", key) as response:
                self.assertEqual(response.status, 503)
                self.assertEqual(await response.json(), {"status": "failed"})

    async def test_rejected_examples_stream_without_export(self):
        case = dict(inputs=[8, 3], actual=9, expected=5)
        with patch.object(worker, "run_job", return_value=dict(status="rejected", counterexample=case)):
            headers = dict(self.auth, Accept=staging.STREAM)
            async with self.post("check", dict(GOOD, implementation="capacity + 1"), headers) as response:
                result = json.loads((await response.read()).splitlines()[-1])
                self.assertEqual(result["counterexample"], case)
                self.assertEqual(result["status"], "rejected")
            async with self.post("export", {"id": result["id"]}) as response:
                self.assertEqual(response.status, 409)

    async def test_expiry_and_caps(self):
        with patch.object(worker, "run_job", return_value={"status": "open"}):
            async with self.post("check", GOOD) as response:
                key = {"id": (await response.json())["id"]}
            async with self.post("export", key) as response:
                self.assertEqual(response.status, 409)
            for _ in range(staging.SNAPSHOTS):
                async with self.post("check", GOOD) as response:
                    self.assertEqual(response.status, 200)
            async with self.post("draft", key) as response:
                self.assertEqual(response.status, 404)
            with patch.object(staging, "TTL", 0):
                async with self.post("check", GOOD) as response:
                    self.assertEqual(response.status, 401)

    async def test_rate_limit(self):
        for _ in range(24):
            async with self.post("draft", {"id": "absent"}) as response:
                self.assertEqual(response.status, 404)
        async with self.post("draft", {"id": "absent"}) as response:
            self.assertEqual(response.status, 429)
        auth = await self.session()
        for _ in range(33):
            async with self.post("draft", {}, {}) as response:
                self.assertEqual(response.status, 401)
        async with self.post("draft", {}, auth) as response:
            self.assertEqual(response.status, 429)

    async def test_stream_cancel_and_broker_unavailable(self):
        started, stopped = asyncio.Event(), asyncio.Event()

        async def blocked(*args):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        with patch.object(worker, "run_job", blocked):
            async with self.post("check", GOOD, dict(self.auth, Accept=staging.STREAM)) as r:
                self.assertEqual(json.loads(await r.content.readline()), {"status": "submitted"})
                await asyncio.wait_for(started.wait(), 2)
                r.close()
            await asyncio.wait_for(stopped.wait(), 2)
        self.stop.set()
        await asyncio.wait_for(self.server, 2)
        async with self.post("check", GOOD) as r:
            self.assertEqual(r.status, 503)
            self.assertEqual(await r.json(), {"status": "failed"})


class ExportTests(unittest.TestCase):
    def test_portable_projects(self):
        implementation, proof = agent.TASKS["ledger"].example
        jobs = [GOOD, dict(op="check", task="ledger", implementation=implementation, proof=proof),
                dict(op="retry", requests=[dict(id=1, side=0, cents=250)]),
                dict(op="vending", short="refund", events=["coin 0", "buy 1"])]
        for job in jobs:
            with self.subTest(job=job), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "antt").symlink_to(agent.ANTT, target_is_directory=True)
                with zipfile.ZipFile(io.BytesIO(staging.package(json.dumps(job).encode()))) as archive:
                    self.assertEqual(json.loads(archive.read("example/request.json")), job)
                    archive.extractall(root)
                subprocess.run([agent.CHECKER, "check", "--no-cache", root / "example/model/Lib.antt"],
                               capture_output=True, timeout=20, check=True)
