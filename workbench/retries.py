"""Replay transfer requests in AnTT and test deliberately incomplete retry policies."""

import json
from pathlib import Path
import random
import re

from agent import invoke, models, ollama, PROJECT

HERE = Path(__file__).resolve().parent
SOURCE = (HERE / "retry/Lib.antt").read_text(encoding="utf8")
MOUNTS = dict(PROJECT["mounts"], ledger=str(HERE / "ledger"))
RETRY_PROJECT = dict(PROJECT, mounts=MOUNTS)
OPENING = (12050, 3000)
LIMIT = 16
OUTCOMES = ("Declined", "Approved", "ID conflict")
THEOREMS = {"recorded", "retry_same", "reject_conflict", "history_total", "history_keeps",
            "replay_append", "delayed_retry", "replay_again"}
POLICIES = {
    "repeat": "Apply every delivery",
    "forget": "Forget declined IDs",
    "blind": "Ignore changed payloads",
}


def validate_requests(requests):
    if not isinstance(requests, list) or not 1 <= len(requests) <= LIMIT:
        raise ValueError(f"Use 1–{LIMIT} deliveries.")
    for q in requests:
        if not isinstance(q, dict) or set(q) != {"id", "side", "cents"}:
            raise ValueError("Every delivery requires id, side and cents.")
        if (any(type(v) is not int for v in q.values()) or not 1 <= q["id"] <= 999999
                or q["side"] not in (0, 1) or not 0 <= q["cents"] <= 99999999):
            raise ValueError("Use a positive six-digit ID or shorter, side 0 or 1 and 0–99999999 cents.")


def checked_trace(requests):
    """Use a fresh kernel report for the model, then normalize the exact delivery list."""
    validate_requests(requests)
    process = invoke(SOURCE, "report", project=RETRY_PROJECT)
    if process.returncode:
        raise RuntimeError("The retry module failed to check. No results.")
    report = json.loads(process.stdout)
    trust = report["trust"]
    decls = report["declarations"]
    if (report["verdict"] != "accepted" or report["caught"] or report["stopped"]
            or report["holes"]["goals"] or report["reused_declarations"]
            or trust["assumed"] or trust["on_trust"] or trust["on_trust_elsewhere"]
            or trust["native_extensions"] != ["nat"] or trust.get("native_warnings")
            or not THEOREMS.issubset(d["name"] for d in decls)
            or not all(d["kernel_checked"] and d["status"] == "admitted" and not d["assumed"] for d in decls)
            or not any(m["name"] == "ledger" and m["kernel_checked"] and m["verdict"] == "accepted"
                       for m in report["modules"])):
        raise RuntimeError("Missing or incomplete proof for the retry model.")
    items = ", ".join(f"({q['id']}, {('false', 'true')[q['side']]}, {q['cents']})" for q in requests)
    source = SOURCE + f"""
result : List (ℕ × ℕ × ℕ)
result = trace (start {OPENING[0]} {OPENING[1]}) [ {items} ]
"""
    process = invoke(source, "nf", "result", project=RETRY_PROJECT)
    parts = re.split(r"\s*∷\s*", process.stdout.strip())
    if process.returncode or parts.pop() != "[]" or len(parts) != len(requests):
        raise RuntimeError("AnTT could not evaluate the complete trace.")
    rows = []
    for part in parts:
        match = re.fullmatch(r"\(([0-9]+),\s*([0-9]+),\s*([012])\)", part)
        if not match:
            raise RuntimeError("Unexpected AnTT reply.")
        rows.append(tuple(map(int, match.groups())))
    return rows, len(decls)


def simulate(requests, policy="reference"):
    """Independent simulator and three intentionally faulty controls. Never a proof."""
    balances = list(OPENING)
    receipts = {}
    for q in requests:
        key, side, amount = q["id"], q["side"], q["cents"]
        if key in receipts and policy != "repeat":
            sender, cents, answer = receipts[key]
            if policy != "blind" and (sender, cents) != (side, amount):
                answer = 2
        else:
            answer = int(balances[side] >= amount)
            if answer:
                balances[side] -= amount
                balances[1 - side] += amount
            if policy != "forget" or answer:
                receipts[key] = side, amount, answer
        yield (*balances, answer)


def audit(requests):
    rows, count = checked_trace(requests)
    if rows != list(simulate(requests)):
        raise RuntimeError("AnTT and the independent replay disagree. Inspect this history.")
    controls = []
    for policy, title in POLICIES.items():
        faulty = list(simulate(requests, policy))
        mismatch = next((i for i, pair in enumerate(zip(rows, faulty)) if pair[0] != pair[1]), None)
        controls.append(dict(policy=policy, title=title, index=mismatch,
                             observed=None if mismatch is None else faulty[mismatch]))
    return dict(requests=requests, rows=rows, controls=controls, checked=count,
                opening=OPENING, outcomes=OUTCOMES)


def stress(seed=42):
    """Finite throughput check in the independent Python simulator."""
    rng = random.Random(seed)
    batch = []
    for i in range(10000):
        q = dict(id=i + 1, side=rng.randrange(2), cents=rng.randrange(1, 5001))
        batch.append(q)
        if i % 4 == 0:
            prior = rng.choice(batch)
            batch.append(prior if i % 8 else dict(prior, side=1 - prior["side"]))
    rows = list(simulate(batch))
    if any(a + b != sum(OPENING) or min(a, b) < 0 for a, b, _ in rows):
        raise RuntimeError("Balance invariant failed in the stress simulation.")
    if rows != list(simulate(batch)) or any(
            row[:2] != rows[-1][:2] or row[2] != rows[i][2]
            for i, row in enumerate(list(simulate(batch + batch))[len(batch):])):
        raise RuntimeError("Batch retry or replay mismatch in the stress simulation.")
    return dict(requests=len(batch), approved=sum(r[2] for r in rows if r[2] != 2),
                conflicts=sum(r[2] == 2 for r in rows), final=rows[-1][:2])


def adversary(model, target):
    """Ollama can propose bounded input data only. The checker scores each proposal."""
    if model not in models() or (target != "explore" and target not in POLICIES):
        raise ValueError("Choose an installed local model and a retry policy.")
    focus = {
        "explore": "You are reviewing a spec that requires only nonnegative balances and a constant total. Find a history where that spec could hide a wrong response or debit.",
        "repeat": "Send the identical, affordable request twice. The second debit would be a mistake.",
        "forget": "Start with an unaffordable transfer from side 1. Fund it from side 0 with a NEW ID. Retry the identical first request, now affordable. Preserve its original decline.",
        "blind": "Change the amount of a request under the same ID. This must be a conflict.",
    }[target]
    prompt = f"""Find a counterexample to this incomplete policy: {POLICIES.get(target, 'only check conservation')}.
Two accounts start at 12050 cents (side 0) and 3000 cents (side 1).
Transfers move cents from side to the other account if funded. A transaction ID
is permanently bound to the first side, amount and decision, including declines.
Identical retries must return that decision without moving money. A changed
side or amount under the same ID must return a conflict without moving money.
Generate 2 to 6 deliveries that expose the policy even though the total never changes.
{focus}
Return JSON with a requests array. Use integer id, side and cents for each delivery."""
    item = {"type": "object", "properties": {
        "id": {"type": "integer", "minimum": 1, "maximum": 999999},
        "side": {"type": "integer", "enum": [0, 1]},
        "cents": {"type": "integer", "minimum": 1, "maximum": 99999999}},
        "required": ["id", "side", "cents"], "additionalProperties": False}
    schema = {"type": "object", "required": ["requests"], "properties": {
        "requests": {"type": "array", "items": item, "minItems": 2, "maxItems": 6}}}
    for attempt in range(1, 4):
        reply = ollama("chat", {"model": model, "stream": False, "format": schema,
                                 "options": {"temperature": 0.4, "num_predict": 512},
                                 "messages": [{"role": "user", "content": prompt}]})
        try:
            requests = json.loads(reply["message"]["content"])["requests"]
            validate_requests(requests)
            if not 2 <= len(requests) <= 6:
                raise ValueError("Wrong number of deliveries.")
        except (ValueError, KeyError, TypeError):
            prompt += "\nThe last proposal was malformed. Use only the specified integer fields."
            continue
        result = audit(requests)
        if any(c["index"] is not None and target in ("explore", c["policy"])
               for c in result["controls"]):
            return dict(result, attempts=attempt, target=target)
        prompt += f"\n{requests} produced identical observations {result['rows']}. Try different inputs."
    raise ValueError("No confirmed counterexample in three proposals. Try another model or scenario.")
