"""Stateless, bounded verification protocol shared by the queue and its sandbox."""

import json
from pathlib import Path
import re
import sys

import agent
import factory
import retries

MAX_REQUEST = 4096
MAX_RESPONSE = 8192

# Start with the familiar walkthroughs, then try boundaries and different sizes.
# Ledger inputs are sender balance, receiver balance and amount in cents.
SAMPLES = {
    "capacity": ((8, 3), (8, 0), (8, 8), (8, 9), (0, 0), (0, 1),
                 (1, 0), (1, 1), (2, 1), (100, 99)),
    "ledger": ((5525, 9525, 5600), (5525, 9525, 5525), (5525, 9525, 5526),
               (5525, 9525, 5500), (0, 0, 0), (0, 1, 1), (1, 0, 1),
               (1, 2, 0), (100, 0, 25), (123, 456, 124)),
    # Overflow inputs are width in bits, balance and deposit in cents. Each balance fits.
    "overflow": ((16, 65500, 36), (16, 65500, 35), (16, 65500, 100), (16, 0, 0), (8, 255, 1),
                 (8, 200, 55), (8, 200, 56), (1, 1, 1), (0, 0, 5), (32, 4294967295, 1)),
}


def expected(key, inputs):
    """Apply the fixed contract to one input. Only AnTT evaluates the user's rule."""
    if key == "capacity":
        capacity, used = inputs
        return max(capacity, used) - used
    if key == "overflow":
        width, balance, amount = inputs
        return [balance + amount, 0] if balance + amount < 2 ** width else [balance, amount]
    sender, receiver, amount = inputs
    if amount <= sender:
        return [sender - amount, receiver + amount, True]
    return [sender, receiver, False]


def sample_rule(key, source):
    """Normalize one fixed batch without the rejected theorem. Never execute checker text."""
    task = agent.TASKS[key]
    cases = SAMPLES[key]
    marker = "\n" + ("pub " if task.public else "") + "correct :"
    definition, separator, _ = source.rpartition(marker)
    if not separator:
        return {}
    calls = [task.name + " " + " ".join(map(str, inputs)) for inputs in cases]
    signature = " × ".join([f"({task.result_type})"] * len(calls))
    query = definition + f"\nexamples : {signature}\nexamples = ({', '.join(calls)})\n"
    try:
        proc = agent.invoke(query, "nf", "examples", timeout=3)
    except (OSError, RuntimeError, ValueError):
        # An optional diagnostic must never replace the original verdict.
        return {}
    if proc.returncode:
        return {}
    # Bound decimal outputs so cents and their sum remain exact in the browser.
    number = r"([0-9]{1,15})"
    row = {"capacity": number, "overflow": rf"\({number},\s*{number}\)"}.get(
        key, rf"\({number},\s*{number},\s*(true|false)\)")
    match = re.fullmatch(r"\(" + r",\s*".join([row] * len(cases)) + r"\)", proc.stdout.strip())
    if not match:
        return {}
    fields = iter(match.groups())
    for inputs in cases:
        actual = int(next(fields))
        if key == "ledger":
            actual = [actual, int(next(fields)), next(fields) == "true"]
        elif key == "overflow":
            actual = [actual, int(next(fields))]
        wanted = expected(key, inputs)
        if actual != wanted:
            return {"counterexample": dict(inputs=list(inputs), actual=actual, expected=wanted)}
    return {"samples_passed": len(cases)}


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field")
    return obj


def parse(raw):
    if not 0 < len(raw) <= MAX_REQUEST:
        raise ValueError("Size")
    try:
        job = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        op = job["op"]
        if op == "check" and set(job) == {"op", "task", "implementation", "proof"}:
            agent.validate(agent.TASKS[job["task"]], job["implementation"], job["proof"])
        elif op == "retry" and set(job) == {"op", "requests"}:
            retries.validate_requests(job["requests"])
        elif op == "vending" and set(job) == {"op", "short", "events"}:
            if job["short"] not in ("hold", "refund"):
                raise ValueError("Policy")
            factory.actions(factory.DEMO, job["events"])
        else:
            raise ValueError("Operation")
    except (KeyError, TypeError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid job") from exc
    return job


def vending_model(job):
    spec = dict(factory.DEMO, short=job["short"])
    source = factory.compile_candidate(spec, dict(
        stocked="leb 1 stock", funded="leb price credit", success=factory.SOLD,
        jam=factory.REFUND, short=factory.POLICY[spec["short"]], empty=factory.REFUND, proof="grind"))
    return spec, source


def verify(job):
    if job["op"] == "check":
        result = agent.check(agent.TASKS[job["task"]], job["implementation"], job["proof"])
        if result["status"] == "verified":
            return {"status": "verified", "checked": len(result["checked"])}
        if result["status"] == "open":
            return {"status": "open", "message": "Complete the remaining proof goals."}
        if result["verdict"] == "rejected:user" and result["errors"]:
            reply = {"status": "rejected", "message": "The checker could not prove the submitted rule."}
            key = job["task"]
            # Leave room for the diagnostic even after the longest queue wait.
            if key in SAMPLES and result["ms"] < 12000 and agent.TASKS[key].name in result["checked"]:
                reply.update(sample_rule(key, result["source"]))
            return reply
        return {"status": "failed"}
    if job["op"] == "retry":
        result = retries.audit(job["requests"])
        return {"status": "verified", "checked": result["checked"], "rows": result["rows"]}
    if job["op"] == "vending":
        spec, source = vending_model(job)
        result = factory.verify(source)
        if result["verified"]:
            return {"status": "verified", "checked": result["checked"],
                    "state": factory.evaluate(spec, source, job["events"])}
    return {"status": "failed"}


def main():
    try:
        job = parse(sys.stdin.buffer.read(MAX_REQUEST + 1))
    except ValueError:
        return {"status": "invalid"}
    try:
        return verify(job)
    except agent.CheckerTimeout:
        return {"status": "timeout"}
    except Exception:
        # A crash, malformed report or failed evaluation has no proof verdict.
        return {"status": "failed"}


if __name__ == "__main__":
    if Path(__file__).resolve() != Path("/lab/workbench/verification.py"):
        sys.exit("Internal sandbox entry point. Use worker.py check.")
    print(json.dumps(main()))
