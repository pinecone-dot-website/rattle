"""A local proof loop. AnTT alone decides whether a candidate is accepted."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler

from tasks import TASKS, Task

ROOT = Path(__file__).resolve().parents[1]
ANTT = ROOT / "antt"
CHECKER = os.environ.get("ANTT") or next(
    (p for profile in ("release", "debug") if (p := ANTT / "target" / profile / "antt").is_file()),
    "antt",
)
PROJECT = {"name": "workbench", "src": ".", "mounts": {"std": str(ANTT / "lib"),
           "native": str(ANTT / "lib/native")},
           "native-extensions": ["nat"]}
DEFAULT_MODEL = "qwen2.5-coder:7b"
MAX_TRIES = 5


class CheckerTimeout(RuntimeError):
    pass


def validate(task, implementation, proof):
    # Only single-line expressions, no comments, declarations or directives.
    for label, value, words in (
        ("implementation", implementation, [*task.args.split(), *task.operators]),
        ("proof", proof, ["omega", "grind", "grind_qf", "refl"]),
    ):
        if not isinstance(value, str) or not value.strip() or len(value) > 256:
            raise ValueError(f"Enter a {label} expression of 1–256 characters.")
        if re.fullmatch(r"\?[a-zA-Z0-9_]*", value):
            continue
        if ("--" in value or not re.fullmatch(r"[a-zA-Z0-9_ +*/(),-]+", value)
                or set(re.findall(r"[a-zA-Z_][a-zA-Z_0-9]*", value)) - set(words)):
            raise ValueError(f"Use one {label} expression with {', '.join(words)}, numbers, "
                             "arithmetic, parentheses or a named hole like ?goal.")


def summarize(task, report, code):
    decls = report["declarations"]
    trust = report["trust"]
    goals, errors = [], []
    for decl in decls:
        for goal in decl["goals"]:
            goals.append({
                "target": goal["goal"]["glued"],
                "context": [f"{c['name']} : {c['type']['glued']}" for c in goal["context"]],
            })
        errors.extend(e.get("finding") or e["message"] for e in decl["errors"])
    if stopped := report["stopped"]:
        errors.append(stopped["message"] if isinstance(stopped, dict) and "message" in stopped
                      else str(stopped)[:1000])
    # Verify every intended declaration actually reached the kernel.
    accepted = (
        code == 0 and report["verdict"] == "accepted" and not report["caught"]
        and not errors and not goals and not report["holes"]["goals"]
        and not trust["assumed"] and not trust["on_trust"] and not trust["on_trust_elsewhere"]
        and trust["native_extensions"] == ["nat"] and not trust.get("native_warnings")
        and not report["reused_declarations"]
        and [d["name"] for d in decls] == [*task.helpers, task.name, "correct"]
        and all(d["kernel_checked"] and d["status"] == "admitted" and not d["assumed"] for d in decls)
    )
    if not accepted and not errors and not goals:
        errors.append("Incomplete kernel verdict. " + report["verdict"])
    return dict(status="verified" if accepted else "open" if goals and not errors else "rejected",
                verdict=report["verdict"], goals=goals, errors=errors,
                checked=[d["name"] for d in decls if d["kernel_checked"]],
                steps=report["counters"]["kernel_steps"])


def invoke(source, command, *args, project=PROJECT, timeout=15):
    with tempfile.TemporaryDirectory(prefix="rattle-check-") as tmp:
        directory = Path(tmp)
        (directory / "antt-project.json").write_text(json.dumps(project))
        file = directory / "Lib.antt"
        file.write_text(source, encoding="utf8")
        try:
            # Inside the worker these files live on a private tmpfs with a hard
            # file size limit. Never buffer an unbounded diagnostic in Python.
            with tempfile.TemporaryFile(dir=tmp) as out, tempfile.TemporaryFile(dir=tmp) as err:
                result = subprocess.run(
                    [CHECKER, command, "--no-cache", "--memory-limit", "512MiB", file, *args],
                    stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=timeout,
                )
                if out.tell() + err.tell() >= 2 * 1024 * 1024:
                    raise RuntimeError("Checker output limit exceeded. No verdict.")
                out.seek(0)
                err.seek(0)
                result.stdout, result.stderr = out.read().decode(), err.read().decode()
                return result
        except FileNotFoundError as exc:
            raise RuntimeError("Build AnTT or set ANTT to the checker executable.") from exc
        except subprocess.TimeoutExpired as exc:
            raise CheckerTimeout(f"AnTT exceeded {timeout} seconds. No verdict.") from exc


def check(task: Task, implementation: str, proof: str):
    validate(task, implementation, proof)
    start = time.monotonic()
    source = task.source(implementation, proof)
    process = invoke(source, "report")
    if process.returncode not in (0, 1) or not process.stdout.strip():
        raise RuntimeError("AnTT could not finish. " + process.stderr[:500])
    result = summarize(task, json.loads(process.stdout), process.returncode)
    return dict(result, implementation=implementation, proof=proof, source=source,
                ms=round((time.monotonic() - start) * 1000))


def transact(implementation, proof, operation, balance, other, amount):
    """Normalize the verified definition on exact decimal cents, never a Python replica."""
    if operation not in ("deposit", "withdraw", "transfer"):
        raise ValueError("Unknown operation.")
    for value in (balance, other, amount):
        if not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,29}", value):
            raise ValueError("Use nonnegative whole cents with at most 30 digits.")
    result = check(TASKS["ledger"], implementation, proof)
    if result["status"] != "verified":
        raise ValueError("Verify the ledger before posting an entry.")
    if operation == "transfer":
        expression = f"transfer {balance} {other} {amount}"
    else:
        # The other account stays untouched on a deposit or withdrawal.
        expression = f"let r = {operation} {balance} {amount} in (r.0, {other}, r.1)"
    source = result["source"] + f"\nentry : ℕ × ℕ × Bool\nentry = {expression}\n"
    process = invoke(source, "nf", "entry")
    match = re.fullmatch(r"\(([0-9]+), ([0-9]+), (true|false)\)", process.stdout.strip())
    if process.returncode or not match:
        raise RuntimeError("AnTT did not return a ledger entry. Balances unchanged.")
    first, second, accepted = match.groups()
    if max(len(first), len(second)) > 30:
        raise ValueError("This entry would exceed the demo's 30-digit balance limit.")
    return dict(balance=first, other=second, accepted=accepted == "true")


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def ollama(path, payload=None):
    req = Request("http://127.0.0.1:11434/api/" + path,
                  json.dumps(payload).encode() if payload else None,
                  {"Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({}), LocalOnly()).open(req, timeout=90 if payload else 2) as res:
            return json.load(res)
    except OSError as exc:
        raise RuntimeError(f"Local Ollama request failed ({exc}). Check the service and model.") from exc


def models():
    return sorted(
        m["name"] for m in ollama("tags")["models"]
        if "cloud" not in m["name"].lower() and not m.get("remote_host")
        and not m.get("remote_model") and m.get("size", 0) > 0
        and m.get("details", {}).get("family") not in ("bert", "nomic-bert", "gpt2")
    )


SYSTEM = """You write AnTT code. Return a JSON object with two strings: implementation and proof.
Replace the right-hand sides of just the function and correct. The initial code may be WRONG.
Each string must be a single expression, no assignment, declarations, comments or Markdown.
Implementation: use only the named arguments, numbers, + - * /, parentheses, min and max.
Natural subtraction stops at zero. Division rounds down. Put spaces around operators.
Use prefix application like min a b. No if, no Rust or Lean syntax.
Proof: omega solves a single true arithmetic equation or inequality. For a product A × B
give (omega, omega); for A × B × C give (omega, omega, omega). No 'by'.
If omega fails, correct the implementation to satisfy the fixed specification for ALL inputs."""


def propose(model, task, current, feedback):
    count = task.contract.count("×") + 1
    shape = "one tactic" if count == 1 else f"a tuple of exactly {count} tactics"
    tactics = ["omega", "grind", "grind_qf", "refl"]
    system = SYSTEM
    fields = {"implementation": {"type": "string"}}
    if task is TASKS["ledger"]:
        system = """Write an AnTT transfer function and its proof. Return four JSON strings.
test: a comparison of the form leb x y which means x ≤ y. Choose when funds suffice.
approved: one triple (new sender, new receiver, true) when the test succeeds.
declined: one triple (new sender, new receiver, false) otherwise.
proof: a tuple of three grind tactics.
Use only sender, receiver, amount, +, -, leb, true, false, parentheses and commas.
Put spaces around operators. No comments, assignment, conditional or Markdown.
The host combines your branches into cond (test) approved declined."""
        fields = {k: {"type": "string"} for k in ("test", "approved", "declined")}
        tactics = ["grind", "grind_qf"]
        current = f"transfer : ℕ → ℕ → ℕ → ℕ × ℕ × Bool\nContract:\n{task.contract}"
    # All current exercises have a flat product of arithmetic goals. Constrain
    # the reply's shape, while leaving the tactic and implementation to the model.
    choices = [t if count == 1 else "(" + ", ".join([t] * count) + ")" for t in tactics]
    fields["proof"] = {"type": "string", "enum": choices}
    prompt = (f"{task.description}\n{current}\nChecker feedback:\n{feedback}\n"
              f"The proof must be {shape}. Use the simplest formula for {task.name} "
              f"with arguments {task.args}. Natural subtraction already clamps to zero.")
    result = ollama("chat", {
        "model": model, "stream": False,
        "format": {"type": "object", "required": list(fields), "properties": fields},
        "options": {"temperature": 0.15, "num_predict": 512},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    })
    if "message" not in result:
        raise RuntimeError(result.get("error", "No reply from Ollama."))
    try:
        data = json.loads(result["message"]["content"])
        # Some models echo the equation's exact left side despite the prompt.
        if task is TASKS["ledger"]:
            implementation = f"cond ({data['test']}) {data['approved']} {data['declined']}"
        else:
            implementation = data["implementation"].strip().removeprefix(f"{task.name} {task.args} = ")
        proof = data["proof"].strip().removeprefix(f"correct {task.args} = ")
        return implementation, proof
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Return a JSON object with strings for " + ", ".join(fields)) from exc


def run(task, implementation, proof, model, tries, generate=propose):
    """Yield each completed attempt and stop at the first kernel acceptance."""
    if type(tries) is not int or not 1 <= tries <= MAX_TRIES:
        raise ValueError(f"Choose 1–{MAX_TRIES} attempts.")
    current = check(task, implementation, proof)
    if current["status"] == "verified":
        yield {"type": "check", "result": current, "attempt": 0}
        return
    feedback = []
    for attempt in range(1, tries + 1):
        yield {"type": "progress", "attempt": attempt}
        try:
            details = json.dumps([current["goals"], current["errors"]], ensure_ascii=False)
            candidate = generate(model, task, current["source"], "\n".join(feedback + [details])[-3000:])
            validate(task, *candidate)
        except ValueError as exc:
            feedback.append(str(exc))
            yield {"type": "invalid", "attempt": attempt, "message": str(exc)}
            continue
        current = check(task, *candidate)
        yield {"type": "check", "attempt": attempt, "result": current}
        if current["status"] == "verified":
            return
        feedback.append("Failed: " + repr(candidate) + ". Try a different expression.")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--tries", type=int, default=3, choices=range(1, MAX_TRIES + 1))
    args = parser.parse_args()
    task = TASKS[args.task]
    if args.model not in models():
        parser.error("Choose an installed local model.")
    for event in run(task, task.starter, "?goal", args.model, args.tries):
        print(json.dumps(event, ensure_ascii=False), flush=True)
    raise SystemExit(0 if event.get("result", {}).get("status") == "verified" else 1)
