# Rattle proof workbench

Give a local model a broken function and a fixed theorem. Watch AnTT check its proposed implementation and proof, then send any remaining goals or errors back to the model. You can edit either expression yourself and recheck it.

The workbench covers arithmetic functions and a two-account ledger in **AnTT**. It runs independently of the Rattle compiler. A passing result says the mathematical function satisfies the displayed theorem for all natural inputs, subject to the [AnTT trusted base](../antt/README.md#trusted-base) and native natural arithmetic. It says nothing about a compiled binary, machine integer overflow, resource use or whether the theorem captures your intent.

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

## Bank ledger

Open [Bank ledger](http://127.0.0.1:8765/#ledger) with the server running. The example starts with $120.50 for Ines and $30.00 for Tomas. Transfer $25.25 to Tomas. The balances become $95.25 and $55.25, still totaling $150.50. Now try sending $56.00 back. The transfer is declined and neither balance changes.

The [AnTT module](ledger/Lib.antt) contains three operations and their proofs. Check it independently from the repository root with `antt/target/debug/antt check --no-cache workbench/ledger/Lib.antt`.

| Operation | Proved behavior |
|---|---|
| Deposit | Succeeds and adds exactly the requested cents to the selected balance. |
| Withdrawal | Succeeds and deducts exactly the request up to and including the full balance. A larger request fails with the original balance. |
| Transfer | Moves exactly the request when funded. An overdraft returns failure and both original balances. The sum of both accounts is invariant in either case. |

Zero is an accepted no-op. The model uses nonnegative integer cents with no machine overflow. The demo limits each amount and resulting balance to 30 decimal digits in cents. Each entry rechecks the module and uses `antt nf` to evaluate the chosen function. The browser handles direction, decimal display and session history. It keeps fictional balances in memory until reset or reload. The proofs cover individual operations, excluding the UI, storage, authentication and concurrent transactions.

Select **Start challenge** to replace the transfer with an unconditional debit and credit. The natural subtraction saturates at zero, so this version can create money. Try `(grind, grind, grind)` as its proof to see AnTT reject it. **Run agent** asks the model to supply the comparison, both return triples and a proof. The server combines those expressions with `cond`. The deposit and withdrawal definitions and proofs stay fixed. Posting is disabled until all six declarations pass. **Load example** restores the original module without resetting balances.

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
