# Rattle proof workbench

Give a local model a broken function and a fixed theorem. Watch AnTT check its proposed implementation and proof, then send any remaining goals or errors back to the model. You can edit either expression yourself and recheck it.

The workbench covers arithmetic functions, a two-account ledger and vending machines in **AnTT**. It runs independently of the Rattle compiler. A passing result says the mathematical function satisfies the displayed theorem for all natural inputs, subject to the [AnTT trusted base](../antt/README.md#trusted-base) and native natural arithmetic. It says nothing about a compiled binary, machine integer overflow, resource use or whether the theorem captures your intent.

For private, resource-limited Linux checks, see the [isolated verification worker](WORKER.md) and [private staging API](STAGING.md). Both run separately from the local web app.

The [public beta runbook](deploy/live/README.md) covers the dedicated verification service, nginx limits, deployment checks and rollback to recorded examples.

## Run locally

Use Python 3.10 or later. The app has no Python package dependencies. From the repository root, build the checker once if needed, then start the server.

```sh
(cd antt && cargo build --locked -p antt)
python3 workbench/server.py
```

Open [the workbench](http://127.0.0.1:8765/). The server binds to the loopback address only. Use `--port` to change ports. It looks for `antt/target/release/antt`, then the debug build, then `antt` on PATH. Set `ANTT` to override this. On Apple Silicon this branch was tested using `cargo +1.96.1 build --locked -p antt` inside `antt/` in place of the pinned nightly.

For **Run agent**, start Ollama with a local coding model. The default is `qwen2.5-coder:7b`. The model picker reads installed models from `127.0.0.1:11434`, skipping cloud tags and remote aliases. No models are downloaded by the workbench. Reload after starting Ollama or installing a model. Manual checks work without Ollama.

1. Start with **Buffer capacity**. Try replacing `?goal` with `omega` while keeping the incorrect implementation. Check the proof and inspect the failing values.
2. Select **Run agent**. The model may change both expressions. The server owns the imports, function signature, contract and project configuration. A malformed reply counts against the attempt limit.
3. Select a row in **Check history** to restore the candidate and run a fresh check. Drafts and history live in the current page until reload.
4. **Export proof** rechecks the current solution and downloads a ZIP containing `Lib.antt` and `antt-project.json`. Unpack it into an empty folder and run the following from the repository root, adjusting the checker path as needed.

```sh
antt/target/debug/antt check --no-cache /path/to/unpacked-folder
```

The exported project mounts the libraries at their absolute paths in this checkout. Update `mounts.std` and `mounts.native` if you move it.

## Software factory

Open [Software factory](http://127.0.0.1:8765/factory) with the server running and a local Ollama coding model available. The first supported domain is vending machines. Try the prefilled request, or use a different policy.

> Sell three cans of Cola at 60 cents each. Accept 10 and 50 cent coins. Refund insufficient payments immediately. Keep credit for cancellation if sold out. Return change and refund jams.

1. **Draft specification** asks the architect to translate the English into a structured proposal. Inspect each product, price, starting quantity, coin denomination and refund policy. Edit any mismatch. Omitted details can become model guesses.
2. **Review contract** asks a second model call to question the draft and propose actions. Compare the advice with the actual rules. The reviewer can be wrong. The formal preview shows the fixed statements with placeholders for the implementation and proof tactics. Edits require a new review.
3. **Approve & build** locks this revision. The engineer chooses stock and credit checks, four result expressions and a proof tactic from a [restricted grammar](factory.py). The server assembles them with the [AnTT template](vending/Machine.antt.in). The model cannot edit the contract. Up to three attempts can use checker feedback. The simulator and export require a complete kernel verdict.
4. Insert coins and choose products. Cancel, exhaust inventory, or check **Jam next selection**. **Run reviewer test** resets to opening stock before playing its proposed actions. The simulator replays up to 50 events using `antt nf`. Reset for a new history. **Check fault** reruns verification on a modified copy and leaves the approved machine unchanged.
5. **Export verified project** rechecks the proof and packages `Lib.antt`, `spec.json` and `antt-project.json`. Check the unpacked source with `antt check --no-cache /path/to/Lib.antt`. The library mounts point to this checkout. Drafts and builds are temporary. Reloading drops the browser's handles, and restarting the server or exceeding its 64-snapshot limit expires old handles.

### What the machine proves

The machine supports 1–4 products priced at 1–9999 cents, 0–99 units of each, and 1–6 distinct coin denominations of 1–9999 cents. Underpayment and empty slots independently either retain credit or refund it. Jams take priority and refund all credit. Successful selections dispense one item and return exact change. A cancellation returns all remaining credit. AnTT checks those cases, changes to the selected slot, preservation of other slots, and by induction the accounting identity for every finite event history starting from the initial machine.

```text
inserted cents = current credit + returned cents + sales revenue
```

The code assumes sequential atomic actions, accurate stock and jam signals, and unlimited exact change. It permits holding credit until another event, with cancellation always available. Product labels are UI metadata. Hardware behavior, eventual delivery, persistence, the interpretation of English and the surrounding web app are outside the proof. Unsupported requirements need human review even if the model misses them.

## Bank ledger

Open [Bank ledger](http://127.0.0.1:8765/#ledger) with the server running. The example starts with $120.50 for Ines and $30.00 for Tomas. Transfer $25.25 to Tomas. The balances become $95.25 and $55.25, still totaling $150.50. Now try sending $56.00 back. The transfer is declined and neither balance changes.

The [AnTT module](ledger/Lib.antt) contains three operations and their proofs. Check it independently from the repository root with `antt/target/debug/antt check --no-cache workbench/ledger/Lib.antt`.

| Operation  | Proved behavior                                                                                                                                       |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Deposit    | Succeeds and adds exactly the requested cents to the selected balance.                                                                                |
| Withdrawal | Succeeds and deducts exactly the request up to and including the full balance. A larger request fails with the original balance.                      |
| Transfer   | Moves exactly the request when funded. An overdraft returns failure and both original balances. The sum of both accounts is invariant in either case. |

Zero is an accepted no-op. The model uses nonnegative integer cents with no machine overflow. The demo limits each amount and resulting balance to 30 decimal digits in cents. Each entry rechecks the module and uses `antt nf` to evaluate the chosen function. The browser handles direction, decimal display and session history. It keeps fictional balances in memory until reset or reload. The proofs cover individual operations, excluding the UI, storage, authentication and concurrent transactions.

Select **Start challenge** to replace the transfer with an unconditional debit and credit. The natural subtraction saturates at zero, so this version can create money. Try `(grind, grind, grind)` as its proof to see AnTT reject it. **Run agent** asks the model to supply the comparison, both return triples and a proof. The server combines those expressions with `cond`. The deposit and withdrawal definitions and proofs stay fixed. Posting is disabled until all six declarations pass. **Load example** restores the original module without resetting balances.

## Retry lab

Open [Retry lab](http://127.0.0.1:8765/retry) after starting the server. This separate experiment uses the checked-in ledger transfer and its proof. It starts with fresh fictional balances on every replay. Deposits and withdrawals remain in the bank ledger exercise.

1. **All faults** shows three ways a transfer system can preserve its total and still get a transaction wrong. Compare the checked and faulty responses in the findings panel.
2. **Delayed decline** starts with Tomas trying to send $50 from a $30 balance. Ines then sends him $25.25. Retrying the first ID still returns the original decline. Move the funding transfer earlier and replay. The first attempt now succeeds.
3. **Retry** appends the same request. Edit its amount or direction to create an ID conflict. **Retry batch** appends the entire queue once. Select **Replay from start** to run the edited sequence. The interactive queue allows 1–16 deliveries, IDs 1–999999 and amounts up to $999,999.99.
4. **Find counterexample** asks the selected local Ollama model for 2–6 deliveries. Open search gives it the intended behavior and the weak requirement that balances stay nonnegative and sum to the starting total. Targeted searches name one fault and give a hint. The model supplies data only. The server validates the input, checks the AnTT model, evaluates the history and compares each response and balance with three intentionally faulty Python policies. It reports success only for an observed difference, with up to three attempts. Finding no difference on a queue establishes no universal claim.
5. **Run 12,500 deliveries** uses a seeded Python simulation, including duplicates and conflicts. It checks the running balances, replays from the beginning and redelivers the entire batch against the saved receipts. This finite test complements the proof. Interactive histories use AnTT directly and must agree with the independent Python implementation.

### Proof scope

Check the [AnTT retry model](retry/Lib.antt) independently from the repository root.

```sh
antt/target/debug/antt check --no-cache workbench/retry/Lib.antt
```

Each request carries an ID, direction and amount in cents. The first delivery applies the [ledger transfer](ledger/Lib.antt) and records both its payload and approval or decline. An identical retry returns that decision with current balances unchanged. Reusing the ID with a different payload returns a conflict and leaves the original receipt intact.

| Theorems                                    | Claim                                                                                                                         |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `recorded`, `retry_same`, `reject_conflict` | First delivery, duplicate and conflict follow the rules above.                                                                |
| `history_keeps`, `delayed_retry`            | A receipt survives any finite intervening sequence and the original reply still holds.                                        |
| `history_total`                             | Any finite history preserves the combined balance.                                                                            |
| `replay_append`                             | Replaying a concatenated history gives the same state as replaying its two parts in order.                                    |
| `replay_again`                              | Redelivering an entire previously processed batch after any intervening history preserves the full state, including receipts. |

The model assumes atomic, sequential delivery and permanent receipts. It gives at most one balance change per ID. It makes no guarantee that a request arrives, that the order of new requests is irrelevant, or that a real database survives a crash. The browser, Python code, transport and adversarial agent are outside the theorem.

## CLI and tests

```sh
python3 workbench/agent.py packets --model qwen2.5-coder:7b --tries 3
python3 -m unittest discover -s workbench -v
```

The CLI prints one JSON event per line and exits successfully only on verification. Exercises are `capacity`, `clamp`, `packets` and `ledger`. The tests need a real checker and use scripted model responses so they work offline.

## Add a contract

Add a trusted entry to [tasks.py](tasks.py) and restart the server. For example, this exercise asks for a rounded-up half.

```python
"pairs": Task(
    "Pair count", "Find the fewest pairs needed to hold n items.",
    "pairs", "n",
    "(n ≤ pairs n * 2) × (pairs n * 2 < n + 2)", "n / 2",
),
```

Use simple lowercase names, space-separated natural arguments and one result of type ℕ. The contract can be a single arithmetic proposition or a flat product of propositions. The implementation accepts the arguments, numerals, parentheses, `min`, `max`, `+`, `-`, `*` and `/`. Natural subtraction stops at zero. Manual proofs can combine `omega`, `grind`, `grind_qf` and `refl` in tuples. For agent proposals the response schema offers one of these tactics repeated to match the product size. Test both a correct solution and a plausible incorrect one before relying on a new contract.

## What counts as verified

Each check runs `antt report --no-cache` on a fresh, single-module project. The server requires a successful process exit, an accepted verdict, every expected declaration checked by the kernel, no holes, no added axioms or unchecked assumptions, and only the native `nat` extension. A tactic failure is feedback. It does not establish that a theorem is false. Treat the toolchain as a research preview and use trusted local projects and models.

The design relates to upstream discussions of [fixed contracts](https://github.com/anthropics/rattle/issues/5), [agent tooling](https://github.com/anthropics/rattle/issues/62), [readable contracts](https://github.com/anthropics/rattle/issues/63) and [structured diagnostics](https://github.com/anthropics/rattle/issues/64). The workbench uses the existing AnTT JSON reports. It does not require the proposed [Rattle build diagnostics](https://github.com/anthropics/rattle/pull/108) or [macOS cache changes](https://github.com/anthropics/rattle/pull/83).
