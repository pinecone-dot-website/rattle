"""Serve the proof workbench on loopback. Uses only the Python standard library."""

import argparse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import zipfile

from agent import check, DEFAULT_MODEL, MAX_TRIES, models, PROJECT, run, TASKS, transact
import retries
import factory

STATIC = Path(__file__).parent / "static"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/factory": ("factory.html", "text/html"), "/factory.js": ("factory.js", "text/javascript"),
         "/factory.css": ("factory.css", "text/css"),
         "/retry": ("retry.html", "text/html"), "/retry.js": ("retry.js", "text/javascript"),
         "/retry.css": ("retry.css", "text/css"),
         "/style.css": ("style.css", "text/css")}


def archive(result):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        package.writestr("Lib.antt", result["source"])
        package.writestr("antt-project.json", json.dumps(PROJECT, indent=2))
        if "spec" in result:
            package.writestr("spec.json", json.dumps(result["spec"], indent=2))
    return buffer.getvalue()


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", "http://" + host) == "http://" + host

    def start(self, mime, code=200):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def emit(self, data):
        self.wfile.write((json.dumps(data, ensure_ascii=False) + "\n").encode())

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == "/api/retry/source":
            self.start("text/plain; charset=utf-8")
            self.wfile.write(retries.SOURCE.encode())
        elif self.path == "/api/tasks":
            self.start("application/json")
            self.emit({key: asdict(task) for key, task in TASKS.items()})
        elif self.path == "/api/models":
            self.start("application/json")
            try:
                self.emit(dict(models=models(), default=DEFAULT_MODEL, limit=MAX_TRIES))
            except RuntimeError as e:
                self.emit(dict(models=[], error=str(e)))
        elif self.path in FILES:
            name, mime = FILES[self.path]
            self.start(mime + "; charset=utf-8")
            self.wfile.write((STATIC / name).read_bytes())
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.send_error(403)
        if self.path not in ("/api/check", "/api/run", "/api/download", "/api/entry", "/api/factory",
                             "/api/retry", "/api/adversary", "/api/stress"):
            return self.send_error(404)
        streaming = False
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= (16384 if self.path == "/api/factory" else 4096):
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(size))
            if self.path == "/api/factory":
                result = factory.api(data["operation"], data)
                if data["operation"] == "export":
                    self.start("application/zip")
                    self.wfile.write(archive(result))
                else:
                    self.start("application/json")
                    self.emit(result)
                return
            if self.path in ("/api/retry", "/api/adversary", "/api/stress"):
                if self.path == "/api/retry":
                    result = retries.audit(data["requests"])
                elif self.path == "/api/adversary":
                    result = retries.adversary(data["model"], data["target"])
                else:
                    result = retries.stress()
                self.start("application/json")
                self.emit(result)
                return
            args = (TASKS[data["task"]], data["implementation"], data["proof"])
            if self.path == "/api/entry":
                if data["task"] != "ledger":
                    raise ValueError("Select Bank ledger.")
                entry = transact(*args[1:], data["operation"], data["balance"], data["other"], data["amount"])
                self.start("application/json")
                self.emit(entry)
            elif self.path == "/api/run":
                if data["model"] not in models():
                    raise ValueError("Select an installed local model.")
                self.start("application/x-ndjson")
                streaming = True
                for event in run(*args, data["model"], data["tries"]):
                    self.emit(event)
                self.emit({"type": "done"})
            else:
                result = check(*args)
                if self.path == "/api/download":
                    if result["status"] != "verified":
                        raise ValueError("Only verified source can be exported.")
                    self.start("application/zip")
                    self.wfile.write(archive(result))
                else:
                    self.start("application/json")
                    self.emit(result)
        except (BrokenPipeError, ConnectionResetError):
            return
        except (TypeError, KeyError, ValueError, RuntimeError, OSError) as e:
            if not streaming:
                self.start("application/json", 400)
            self.emit({"type": "error", "message": str(e)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Rattle proof workbench at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
