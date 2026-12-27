"""Check the worker through a Unix socket or the local TLS virtual host."""

import argparse
import http.client
import io
import json
import socket
import zipfile

HOST = "fable-mvp.fyi"
ORIGIN = "https://" + HOST
GOOD = {"op": "check", "task": "capacity", "implementation": "capacity - used", "proof": "omega"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def request(path, body=None, token=None, *, origin=ORIGIN, extra=None):
    if args.socket:
        client = http.client.HTTPConnection(HOST, timeout=38)
        client.sock = socket.socket(socket.AF_UNIX)
        client.sock.settimeout(38)
        client.sock.connect(args.socket)
    else:
        client = http.client.HTTPSConnection(HOST, timeout=38)
        client._create_connection = lambda *a, **kw: socket.create_connection(
            ("127.0.0.1", 443), timeout=38
        )
    headers = {
        "Origin": origin,
        "Content-Type": "application/json",
        "User-Agent": "Fable-origin-trial/live",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        client.request(
            "GET" if body is None else "POST",
            path,
            None if body is None else json.dumps(body),
            headers | (extra or {}),
        )
        reply = client.getresponse()
        return reply.status, reply.read()
    finally:
        client.close()


def expect(path, body, code, **kwargs):
    status, data = request(path, body, **kwargs)
    require(status == code, f"{path} expected {code}, received {status}")
    return data


def run():
    if not args.socket:
        for name in ("playground", "ledger", "retry", "factory", "overflow"):
            page = expect(f"/experiments/{name}/", None, 200)
            require(b"Live beta" in page and b"Recorded example" in page, "Wrong build")
    if args.edge:
        expect("/api/session", {}, 403, origin="https://example.invalid")
        expect("/api/session", None, 405)
        expect("/api/draft", {}, 404)
        expect("/api/check?test=1", {}, 404)
        expect("/api/check", {"padding": "a" * 4096}, 413)
    token = json.loads(expect("/api/session", {}, 200))["token"]
    expect("/api/check", GOOD, 401)
    data = expect("/api/check", GOOD, 200, token=token, extra={"Accept": "application/x-ndjson"})
    rows = [json.loads(row) for row in data.splitlines()]
    require(rows[0]["status"] == "submitted" and rows[-1]["status"] == "verified", "No verified stream")
    key = {"id": rows[-1]["id"]}
    archive = expect("/api/export", key, 200, token=token)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        require(json.loads(z.read("example/request.json")) == GOOD, "Wrong ZIP")
        require(z.read("example/model/Lib.antt"), "Missing model")
    print("PASS session, authorization, verified stream and rechecked ZIP")
    if args.limits:
        require(args.socket and args.edge, "Use only on the disposable edge")
        # Exercise IP accounting with invalid sessions, without submitting more jobs.
        for i in range(12):
            status, _ = request("/api/check", GOOD, extra={"X-Forwarded-For": f"192.0.2.{i + 1}"})
            if status == 429:
                print("PASS per-peer limit")
                return
            require(status == 401, f"Unexpected quota response {status}")
        raise RuntimeError("Missing rate limit")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket")
    parser.add_argument("--edge", action="store_true")
    parser.add_argument("--limits", action="store_true")
    args = parser.parse_args()
    run()
