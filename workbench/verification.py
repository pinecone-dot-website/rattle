"""Stateless, bounded verification protocol shared by the queue and its sandbox."""

import json
from pathlib import Path
import sys

import agent
import factory
import retries

MAX_REQUEST = 4096
MAX_RESPONSE = 8192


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
            return {"status": "rejected", "message": "The checker could not prove the submitted rule."}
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
