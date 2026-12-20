"""Exercise the staging UI with a real relay and no listening API socket."""

import argparse
import asyncio
import tempfile
from pathlib import Path

import check_preview
import preview
from aiohttp.test_utils import TestServer
from playwright.sync_api import sync_playwright


def exercise():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page()
        errors, statuses = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: statuses.append(r.status) if "/api/" in r.url else None)
        check_preview.recordings(page)
        # One submission per editor plus two guided repairs at each width.
        assert statuses == [503] * 18, statuses
        assert not errors, errors
        browser.close()
        print("PASS 18 unavailable responses from the local relay")


async def main(environment):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "site"
        build = await asyncio.create_subprocess_exec(
            "hugo",
            "--environment",
            environment,
            "--minify",
            "--panicOnWarning",
            "--destination",
            str(root),
            cwd=Path(__file__).resolve().parent,
        )
        if await build.wait():
            raise RuntimeError("Staging build failed")
        app = preview.create_app(root, Path(temp) / "missing.sock")
        async with TestServer(app, host="127.0.0.1") as server:
            preview.HOST = f"127.0.0.1:{server.port}"
            check_preview.BASE = "http://" + preview.HOST
            await asyncio.to_thread(exercise)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=("staging", "live"), default="staging")
    asyncio.run(main(parser.parse_args().environment))
