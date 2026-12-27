"""Generate static lab recordings with the same no-cache checks as the workbench."""

import ast
import json
from pathlib import Path
import subprocess

import agent
import factory
import retries

HERE = Path(__file__).resolve().parent
DEST = HERE / "site/data/recordings.json"


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def retry():
    histories = {
        "duplicate": ("repeat", [(1, 0, 2525), (1, 0, 2525)]),
        "late": ("forget", [(1, 1, 5000), (2, 0, 2525), (1, 1, 5000)]),
        "conflict": ("blind", [(1, 0, 2525), (1, 0, 2526)]),
        "fresh": ("repeat", [(1, 0, 2525), (2, 0, 2525)]),
    }
    cases = {}
    for name, (policy, history) in histories.items():
        requests = [dict(id=i, side=side, cents=cents) for i, side, cents in history]
        result = retries.audit(requests)
        comparison = list(retries.simulate(requests, policy))
        rows = result["rows"]
        require(rows[:-1] == comparison[:-1] and (rows == comparison) == (name == "fresh"),
                f"Unexpected divergence in {name}")
        require(all(a + b == sum(result["opening"]) for a, b, _ in rows + comparison),
                "A retry example changed the total")
        cases[name] = dict(requests=requests, checked=rows, comparison=comparison)
    return dict(data=dict(cases=cases, opening=result["opening"], outcomes=result["outcomes"]),
                proofs=[dict(title="Payment receipts", count=result["checked"], source=retries.SOURCE),
                        dict(title="Imported ledger", **ledger_proof())])


def ledger_proof():
    task = agent.TASKS["ledger"]
    checked = agent.check(task, *task.example)
    require(checked["status"] == "verified", "Ledger proof failed")
    return dict(count=len(checked["checked"]), source=checked["source"])


def evaluate_many(source, expressions, value_type):
    """Evaluate a batch of closed terms. No theorem is assumed for the broken control."""
    results = []
    for offset in range(0, len(expressions), 20):
        terms = expressions[offset:offset + 20]
        signature = " × ".join([f"({value_type})"] * len(terms))
        query = source + f"\nexamples : {signature}\nexamples = ({', '.join(terms)})\n"
        proc = agent.invoke(query, "nf", "examples")
        require(proc.returncode == 0, f"AnTT evaluation failed: {proc.stderr[:500]}")
        values = ast.literal_eval(proc.stdout.replace("true", "True").replace("false", "False"))
        results.extend(values if len(terms) > 1 else [values])
    require(len(results) == len(expressions), "Incomplete AnTT evaluation")
    return results


def comparison(key, solution, expressions, value_type):
    task = agent.TASKS[key]
    good = agent.check(task, *solution)
    bad = agent.check(task, task.starter, solution[1])
    require(good["status"] == "verified", f"{key} proof failed")
    require(bad["status"] == "rejected" and task.name in bad["checked"]
            and "correct" not in bad["checked"] and bad["errors"], f"Unexpected {key} fault verdict")
    # The faulty function is valid on its own. Drop only its rejected theorem.
    definition = bad["source"].rsplit("\n" + ("pub " if task.public else "") + "correct :", 1)[0]
    data = dict(checked=evaluate_many(good["source"], expressions, value_type),
                comparison=evaluate_many(definition, expressions, value_type))
    return dict(data=data, proofs=[dict(title="Reference program", count=len(good["checked"]),
                                      source=good["source"]),
                                  dict(title="Rejected proof attempt", source=bad["source"])])


def ledger():
    amounts = range(5500, 5601)
    expressions = [f"transfer 5525 9525 {n}" for n in amounts]
    result = comparison("ledger", agent.TASKS["ledger"].example, expressions, "ℕ × ℕ × Bool")
    for n, good, bad in zip(amounts, result["data"]["checked"], result["data"]["comparison"]):
        require(sum(good[:2]) == 15050 and good[2] == (n <= 5525)
                and (good == bad) == (n <= 5525), f"Unexpected ledger results at {n}")
    result["data"].update(minimum=amounts.start, opening=[9525, 5525])
    return result


def playground():
    expressions = [f"remaining 8 {used}" for used in range(13)]
    result = comparison("capacity", ("capacity - used", "omega"), expressions, "ℕ")
    data = result["data"]
    require(data["checked"] == [max(8 - n, 0) for n in range(13)]
            and data["comparison"] == [8 + n for n in range(13)], "Unexpected capacity results")
    data["capacity"] = 8
    return result


def overflow():
    """A 16-bit gift card at $655.00. Every value comes from AnTT and must match Python."""
    task = agent.TASKS["overflow"]
    width, opening, amounts = 16, 65500, range(0, 101)
    cap = 2 ** width
    good = agent.check(task, *task.example)
    require(good["status"] == "verified", "Overflow proof failed")
    rules = {"wrapping": "(wrapping_add width balance amount, 0)",
             "saturating": "(saturating_add width balance amount, 0)"}
    proofs = [dict(title="Checked deposit", count=len(good["checked"]), source=good["source"])]
    for key, implementation in rules.items():
        bad = agent.check(task, implementation, task.example[1])
        require(bad["status"] == "rejected" and "deposit" in bad["checked"]
                and "correct" not in bad["checked"] and bad["errors"], f"Unexpected {key} verdict")
        proofs.append(dict(title=key.capitalize() + " deposit", source=bad["source"], failed="correct"))
    # Evaluate all three rules from the verified module, which defines each helper.
    terms = [f"deposit {width} {opening} {n}" for n in amounts]
    terms += [f"(wrapping_add {width} {opening} {n}, 0)" for n in amounts]
    terms += [f"(saturating_add {width} {opening} {n}, 0)" for n in amounts]
    values = evaluate_many(good["source"], terms, "ℕ × ℕ")
    count = len(amounts)
    cases = dict(checked=values[:count], wrapping=values[count:2 * count], saturating=values[2 * count:])
    for n, checked, wrapping, saturating in zip(amounts, *cases.values()):
        total = opening + n
        require(list(checked) == ([total, 0] if total < cap else [opening, n]), f"Checked rule at {n}")
        require(list(wrapping) == [total % cap, 0], f"Wrapping rule at {n}")
        require(list(saturating) == [min(total, cap - 1), 0], f"Saturating rule at {n}")
        require(sum(checked) == total, f"Checked deposit lost money at {n}")
    require(sum(cases["wrapping"][36]) == 0 and sum(cases["saturating"][100]) == 65535,
            "Unexpected overflow story")
    return dict(data=dict(cases, width=width, opening=opening, minimum=amounts.start), proofs=proofs)


def vending():
    spec = factory.DEMO
    choices = dict(stocked="leb 1 stock", funded="leb price credit", success=factory.SOLD,
                   jam=factory.REFUND, short=factory.KEEP, empty=factory.REFUND, proof="grind")
    histories = {
        "short": ["coin 0", "buy 0"],
        "change": ["coin 1", "buy 0"],
        "jam": ["coin 1", "jam 0"],
        "cancel": ["coin 1", "coin 0", "cancel"],
        "empty": ["coin 1", "coin 0", "buy 1"] * 2,
    }
    proofs = []
    for policy, title in [("hold", "Keep partial credit"), ("refund", "Refund partial credit")]:
        model = dict(spec, short=policy)
        source = factory.compile_candidate(model, dict(choices, short=factory.POLICY[policy]))
        verdict = factory.verify(source)
        require(verdict["verified"], f"Vending proof failed for {policy}")
        proofs.append(dict(title=title, count=verdict["checked"], source=source))
        # Policies differ only on underpayment. Store the other histories for hold.
        if policy == "hold":
            states = {(): factory.evaluate(model, source, [])}
            cases = {}
            for key, events in histories.items():
                steps = []
                for i, event in enumerate(events, 1):
                    prefix = tuple(events[:i])
                    if prefix not in states:
                        states[prefix] = factory.evaluate(model, source, list(prefix))
                    steps.append(dict(event=event, **states[prefix]))
                cases[key] = steps
        else:
            cases["refund"] = [dict(event=event, **factory.evaluate(model, source, histories["short"][:i]))
                               for i, event in enumerate(histories["short"], 1)]
    require(cases["short"][-1]["credit"] == 25 and cases["refund"][-1]["returned"] == 25
            and cases["jam"][-1]["returned"] == 100 and cases["change"][-1]["returned"] == 25
            and cases["empty"][-1]["sold"] == 1 and cases["empty"][-1]["returned"] == 125
            and cases["cancel"][-1]["returned"] == 125, "Unexpected vending results")
    for title, change, theorem in [
        ("Lost jam refund", dict(jam="(0, stock, 0, 0)"), "jammed"),
        ("Lost change", dict(success="(0, stock - 1, 0, 1)"), "covered"),
        ("Unchanged stock", dict(success="(0, stock, credit - price, 1)"), "sale_stock"),
    ]:
        broken = factory.compile_candidate(spec, dict(choices, **change))
        verdict = factory.verify(broken)
        require(not verdict["verified"] and theorem in verdict["failures"] and verdict["errors"],
                f"Unexpected verdict for {title}")
        proofs.append(dict(title=title, source=broken, failed=theorem))
    return dict(data=dict(cases=cases, initial=states[()]), proofs=proofs)


def main():
    # Keep the recording stable across site-only commits. Never claim that
    # local edits to the models came from a clean revision.
    inputs = ["../antt", "agent.py", "factory.py", "tasks.py", "retries.py", "ledger", "overflow", "retry", "vending"]
    revision = subprocess.check_output(["git", "log", "-1", "--format=%h", "--", *inputs],
                                       cwd=HERE, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain", "--", *inputs], cwd=HERE):
        revision += " + local changes"
    records = {}
    for name, build in [("retry", retry), ("ledger", ledger), ("playground", playground), ("factory", vending),
                        ("overflow", overflow)]:
        print(f"Recording {name}…", flush=True)
        records[name] = dict(revision=revision, **build())
    DEST.parent.mkdir(exist_ok=True)
    temporary = DEST.with_suffix(".tmp")
    temporary.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(DEST)


if __name__ == "__main__":
    main()
