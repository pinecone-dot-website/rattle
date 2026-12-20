# Private verification worker

[worker.py](worker.py) runs one isolated AnTT job at a time for the four [Phase 2B labs](PUBLIC_LAB_PLAN.md). The broker listens on a private Unix socket. Only a trusted local client running under the same account should connect. The public beta uses the HTTP adapter to submit checks.

## Run on Linux

Use an unprivileged account with a systemd user manager, cgroup v2 CPU, memory, swap and PID controls, unprivileged user namespaces, non-setuid [Bubblewrap](https://manpages.debian.org/bookworm/bubblewrap/bwrap.1.en.html) and distro Python 3.11+. Use a trusted, clean release tree. Keep the matching AnTT libraries and symlink targets together as described in [the build notes](BENCHMARKS.md). From the repository root, build once if needed, then run the tests.

```sh
(cd antt && cargo build --release --locked -p antt)
/usr/bin/python3 -m unittest discover -s workbench
/usr/bin/python3 workbench/check_worker.py
```

The integration test creates a temporary systemd slice and socket. It checks namespaces, environment, read-only mounts and fresh scratch space, runs the real checker, disconnects mid-job, sends eight simultaneous 50-event requests and checks for leftover processes and socket files. The trial reports queue times, memory events and peak memory where available. Missing isolation controls fail the trial. Avoid using the development server as a fallback.

Start a foreground broker in a new private directory. Use the same socket path in a second terminal.

```sh
mkdir -m 700 "$XDG_RUNTIME_DIR/fable"
/usr/bin/python3 workbench/worker.py serve "$XDG_RUNTIME_DIR/fable/jobs.sock"
```

```sh
echo '{"op":"check","task":"capacity","implementation":"capacity - used","proof":"omega"}' |
  /usr/bin/python3 workbench/worker.py check "$XDG_RUNTIME_DIR/fable/jobs.sock"
```

Stop with Ctrl-C or SIGTERM. The broker cancels pending checks and removes its socket. A pre-existing socket path is refused.

## Protocol

Send one newline-terminated UTF-8 JSON object per connection and keep the connection open for one JSON line in reply. Disconnecting or sending additional data cancels pending work. The [validator](verification.py) rejects duplicate and unexpected fields. It runs before admission and again inside the sandbox.

```json
{"op":"check","task":"ledger","implementation":"(sender - amount, receiver + amount, true)","proof":"(grind, grind, grind)"}
```
```json
{"op":"retry","requests":[{"id":1,"side":0,"cents":2525},{"id":1,"side":0,"cents":2525}]}
```
```json
{"op":"vending","short":"hold","events":["coin 1","buy 0","cancel"]}
```

- **check** accepts two restricted expressions up to 256 characters each for capacity, clamp, packets or ledger. Imports, declarations and contracts are fixed by [tasks.py](tasks.py).
- **retry** rechecks the model and evaluates 1–16 deliveries against the reference simulation. Each row gives the two balances in cents and a decision code (0 declined, 1 approved, 2 ID conflict).
- **vending** rechecks the bundled Water and Tea machine with underpayment set to hold or refund. Up to 50 events select a coin, purchase, jam or cancellation. Slot numbers start at zero. The result includes credit, inserted, returned and earned cents, units sold and remaining stocks.

A successful reply includes `status` set to `verified` and the number of checked declarations. Retry and vending add `rows` or `state`. Started jobs include `wait_ms` and end-to-end `elapsed_ms`. An incomplete proof returns `open` and a user proof error returns `rejected`. Treat `invalid`, `busy`, `timeout` and `failed` as **no proof verdict**. Raw diagnostics, paths, model calls, uploads and project overrides are outside the protocol.

After a user proof rejection for capacity or ledger, the worker can evaluate the checked function separately from its rejected theorem. One extra uncached AnTT invocation evaluates ten fixed inputs in the same sandbox with a three-second timeout. Skip it if the proof check took 12 seconds or more. The original job limits still apply. The broker checks the inputs, output types and expected answer against the fixed contract. A rejection can include the first mismatch, for example

```json
{"status":"rejected","counterexample":{"inputs":[8,3],"actual":9,"expected":5}}
```

Parking inputs are capacity and occupied spaces. Ledger inputs are sender balance, receiver balance and payment in cents. A ledger result gives the two new balances and the approval flag. If all examples match, the rejection carries `samples_passed: 10`. Neither result allows export. An invalid definition, evaluation error, timeout or output outside the 15-digit display range leaves the rejection without sample evidence. Open proofs and verified submissions skip the search.

## Limits and trust boundary

| Resource | Limit |
| --- | --- |
| Active and queued jobs | 1 running, 1 waiting, 16 client handlers |
| Request and sandbox reply | 4 KiB and 8 KiB, 2 seconds to read a request |
| Queue wait | 15 seconds, then busy |
| Execution | 15 seconds per AnTT invocation, 22 seconds per job, 32 seconds including queue time |
| Job scope | 0.5 CPU, 384 MiB, zero swap, 64 tasks, 24-second systemd runtime limit |
| Files | 16 MiB fresh scratch, 2 MiB per file, combined checker output below 2 MiB, 128 open descriptors |

[The launcher](worker_sandbox.py) checks the effective controller files inside each [transient scope](https://manpages.debian.org/bookworm/systemd/systemd-run.1.en.html) before starting the guest. Bubblewrap drops capabilities, clears inherited environment variables, isolates the network and process namespaces, and mounts only the runtime, checker, libraries and required workbench files alongside a private proc filesystem, null device and scratch space. The test bundle can supply extracted Bubblewrap and Python runtimes in sibling directories. All mounted runtime and source trees must be free of secrets. Checker invocations disable the cache.

The broker runs outside the per-job cap. The sandbox shares the host kernel and trusts the checker and its dependencies. Review the [upstream security warnings](../README.md#security-considerations) before staging. The socket has no remote authentication, session ownership, rate limits or export service. Keep it private. See the [remaining release checks](PUBLIC_LAB_PLAN.md).

## Debian WSL 2 trial

On 19 December 2026, the original four-slot waiting queue used the [benchmarked x86-64 checker](BENCHMARKS.md), CPython 3.11.18 and Bubblewrap 0.12.0. The test slice peaked at **186.11 MiB** with zero memory limit or out-of-memory events. This includes the broker, test client, probes and transient job scopes. The 384 MiB limit applies to each job scope. These are single-run end-to-end times on the home desktop.

| Scenario | Result | Seconds |
| --- | --- | ---: |
| Extra field | Invalid | 0.001 |
| Capacity | Verified | 0.431 |
| Unfinished proof | Open | 0.491 |
| Ledger proof | Verified | 0.951 |
| Faulty ledger | Rejected | 0.998 |
| Retry, 16 deliveries | Verified | 6.650 |
| Vending, 50 events | Verified | 6.960 |

After disconnecting a vending request, a capacity check waited 19 ms and completed in 0.462 s. In a burst of eight 50-event replays, three returned busy in 3 ms. Two more returned busy after 15.004 s. The other three verified in 6.668, 13.283 and 19.728 s including waits of 1, 6,666 and 13,280 ms. The test found no remaining worker processes or socket at shutdown.

The Pi 5 passed the namespace and scratch-space probes. Its kernel had memory control disabled, so the worker refused a real job. Keep it for ARM64 checks until it can enforce the same limits. See the [shared Droplet trials](BENCHMARKS.md#shared-droplet-trials) for queue and hosting recommendations.
