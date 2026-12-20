# Phase 2B · AnTT verification benchmarks

## 19 December 2026 · First Linux trials

Both machines completed all four labs and rejected both faulty proofs at each CPU quota. All 92 admitted requests across four runs returned the expected results with zero timeouts. The Windows desktop running Debian WSL 2 was faster and could enforce the proposed memory cap. The [isolated worker trial on WSL](WORKER.md#debian-wsl-2-trial) followed. The Pi remains useful for ARM64 testing.

Median service time in seconds over three serial requests per cell, excluding queue delay

| Request              | WSL 0.5 CPU | Pi 0.5 CPU | WSL 1 CPU | Pi 1 CPU |
| -------------------- | ----------: | ---------: | --------: | -------: |
| Playground           |       0.379 |      0.510 |     0.160 |    0.264 |
| Ledger               |       1.690 |      2.598 |     0.747 |    1.284 |
| Retry, 16 deliveries |       4.990 |      7.983 |     2.268 |    3.980 |
| Vending, 50 events   |       5.024 |      8.021 |     2.286 |    3.997 |
| Bad ledger           |       0.908 |      1.401 |     0.403 |    0.715 |
| Bad refund           |       2.609 |      4.115 |     1.161 |    2.084 |

Each burst admitted five requests in order, starting with retry and vending, followed by ledger, bad ledger and playground. The harness returned busy for the remaining three.

| Trial       | Peak checker RSS | Peak cgroup charge | Longest queue wait | Last completion |
| ----------- | ---------------: | -----------------: | -----------------: | --------------: |
| WSL 0.5 CPU |        83.88 MiB |           88.5 MiB |           12.663 s |        12.988 s |
| Pi 0.5 CPU  |        79.80 MiB |        Unavailable |           19.893 s |        20.400 s |
| WSL 1 CPU   |        83.06 MiB |           79.6 MiB |            5.679 s |         5.839 s |
| Pi 1 CPU    |        84.48 MiB |        Unavailable |            9.943 s |        10.204 s |

WSL reported a 384 MiB cgroup cap, zero swap allowance and zero memory limit or OOM events in both runs. Its Intel Core i7-8700 exposed 12 logical CPUs and 5.7 GiB RAM to Debian. The four-core Pi 5 ran Debian 12 on ARM64 with 15 GiB visible. Both enforced CPU quotas. The Pi booted with `cgroup_disable=memory`, so its results measure checker RSS without a group memory cap.

These fixed workloads used a benchmark queue. See the [shared Droplet trials](#shared-droplet-trials) for end-to-end timings through the isolated worker with a separate queue deadline.

### Build provenance

The models and checker came from `1539921e6` with Rust `nightly-2026-08-15` and the locked release profile. The Mac cross-build took 9m 31s. The Pi native build took 24m 34s. The WSL package included CPython 3.11.18. The Pi used system Python 3.11.2.

| Artifact             | SHA-256                                                            |
| -------------------- | ------------------------------------------------------------------ |
| Linux x86-64 checker | `be51ac12b5d04a868abd1977af21281799bd161064a1789fca05eab5b6c04b2c` |
| Linux ARM64 checker  | `be2346a4d33d2f610e2e4215fca95428940ae99c6b924eed830c66fa07652c24` |
| Benchmark script     | `66e3ef86b724def709c647f7bdd983da7deb9a8dade8614ff5f41dc183e0ead6` |

## Method

[benchmark.py](benchmark.py) runs six fixed requests three times each, then submits eight requests together to a single worker with four waiting slots. It reports a busy result for excess requests. The queue belongs to the benchmark. No web server, network inference or production queue participates.

Each request starts a fresh Python process and uses the [workbench](README.md) with caching disabled. The times include Python startup, checker invocations and validation. For the ledger, retry and vending requests the worker checks the proof and evaluates a scenario. The 15-second timeout applies separately to each AnTT invocation. A failed process or a missing verdict fails the test, including for the two intentionally broken examples.

- **Playground** checks the corrected subtraction rule.
- **Ledger** checks the module and confirms a $56 transfer from $55.25 leaves both balances unchanged.
- **Retry** checks a 16-delivery trace against an independent simulation and detects all three faulty policies.
- **Vending** checks the machine and evaluates a 50-event history including jams and stockouts. The expected outcome is two sales, $1.50 earned and $18.50 returned.
- **Bad ledger** and **bad refund** require rejection of the overdraft and jam-refund faults respectively.

The per-request memory figure is the largest child process RSS reported by the OS. It excludes the Python processes. Where available, cgroup `memory.peak` measures the whole trial, including Python and memory charged for file caches. These measures describe different things.

## Reproduce on Linux

Use Python 3.10+ and the Rust toolchain pinned in [rust-toolchain.toml](../antt/rust-toolchain.toml). From the repository root, build the checker outside the trial limits. Keep the matching `antt/lib` and `antt/third_party` trees together so symlinks resolve.

```sh
(cd antt && cargo build --release --locked -j 2 -p antt)
systemd-run --user --scope -p CPUQuota=50% -p MemoryMax=384M -p MemorySwapMax=0 \
  python3 -u workbench/benchmark.py
```

Check the actual limits in the output. Half a CPU should read `50000 100000`, memory should read `402653184` bytes and swap should read `0`. Repeat with `CPUQuota=100%` for a one-CPU comparison. On a machine without a memory controller omit both memory properties and label that run as uncapped. The script also runs directly with `python3 workbench/benchmark.py` for a local smoke test.

For the WSL trial the Mac built the x86-64 Linux release using the same pinned Rust nightly with the Linux target installed. The build used the following command from `antt/`.

```sh
uvx --with ziglang==0.14.1 --from cargo-zigbuild==0.25.1 cargo-zigbuild zigbuild \
  --locked --release -j 4 -p antt --target x86_64-unknown-linux-gnu.2.35
```

Place the resulting Linux executable at `antt/target/release/antt` on the test machine or set `ANTT` to its absolute path. The benchmark prints the executable's SHA-256 digest for comparison.

## Shared Droplet trials

On 19 December 2026 in Boise (20 December, 05:05–05:10 UTC), two private trials ran on the shared one-vCPU, 2 GB Debian 13 host. **Use one running job and one waiting slot for private staging.** Both bursts completed two jobs. The shorter queue returned busy to the other six within 16 ms. With four waiting slots, three callers waited 15 seconds just to receive busy.

The host ran [check_worker.py](check_worker.py) through a private Unix socket under the existing unprivileged SSH account. It used distro Python 3.13.5, an extracted Bubblewrap 0.12.0 and the x86-64 binary identified above. The six worker unit tests passed. Each job had 0.5 CPU, 384 MiB RAM, zero swap allowance and 64 tasks. The second trial used a temporary copy with admission capped at two jobs including the running job and `chrt -i 0` before the sandbox launcher. The repository defaults remain unchanged. No HTTP endpoint, nginx changes or persistent services were involved.

| End-to-end measurement                          | Four waiting, default priority | One waiting, idle priority |
| ----------------------------------------------- | -----------------------------: | -------------------------: |
| Invalid input refused                           |                        0.001 s |                    0.001 s |
| Playground verified                             |                        0.884 s |                    0.999 s |
| Unfinished proof left open                      |                        0.875 s |                    0.933 s |
| Ledger verified                                 |                        2.266 s |                    2.741 s |
| Faulty ledger rejected                          |                        2.396 s |                    2.433 s |
| Retry verified, 16 deliveries                   |                       12.914 s |                   12.730 s |
| Vending verified, 50 events                     |                       12.617 s |                   12.839 s |
| Wait after cancelling a vending job             |                           3 ms |                       6 ms |
| First and second of eight long replays verified |            12.336 s / 26.297 s |        12.256 s / 24.519 s |
| Queue wait for second completion                |                       12.329 s |                   12.247 s |
| Immediate busy / busy at queue deadline         |                          3 / 3 |                      6 / 0 |
| Trial slice peak                                |                      79.22 MiB |                  79.88 MiB |
| Lowest available host memory sampled            |                      1,074 MiB |                  1,065 MiB |

The slice includes the broker, test client, sandbox and checker. Page cache attribution and runtime differences limit comparisons with WSL. Neither trial had a checker timeout, out-of-memory event or swap-out. About 97 MiB of host swap was already in use. Both passed the isolation, disconnect, shutdown and cleanup checks. The temporary directory was removed after confirming no trial scopes, sockets or checker processes remained.

### Effect on other sites

The monitor made a fresh HTTPS GET of each home page via loopback with certificate verification every 1.5 seconds. Tests included TLS negotiation, nginx and the application backends for Tabs and Signals. All **625 requests returned HTTP 200** with nonempty bodies. Each site had 12 baseline and 10 recovery samples per trial, plus 41 and 40 samples under load respectively.

| Site                      | Default median ms before / during / after | Idle median ms before / during / after | Under-load p95 ms default / idle |
| ------------------------- | ----------------------------------------: | -------------------------------------: | -------------------------------: |
| fable-mvp.fyi             |                       8.67 / 14.60 / 8.18 |                    8.43 / 12.21 / 9.87 |                    20.20 / 17.69 |
| owneroperators.online     |                       8.94 / 12.65 / 8.11 |                    7.41 / 12.21 / 9.88 |                    20.46 / 19.67 |
| rack.and.pinecone.website |                        8.54 / 9.02 / 7.96 |                    7.26 / 11.75 / 9.02 |                    21.31 / 17.94 |
| tabs.pinecone.website     |                     12.48 / 15.91 / 11.98 |                  11.39 / 19.88 / 13.89 |                    29.75 / 31.61 |
| signals.pinecone.website  |                     11.25 / 17.25 / 10.16 |                  10.13 / 16.51 / 11.96 |                    28.00 / 26.67 |

The monitor would stop for an HTTP failure, a response over one second, two consecutive responses more than 25 ms above that site's baseline median, available memory below 650 MiB, new swap-outs or more than 256 pages swapped in. None triggered. Median latency rose by up to 8.49 ms. Idle priority showed no consistent improvement. The two runs changed both queue length and priority, so they cannot establish the independent effect of priority.

These short measurements cover five origin paths during a quiet period. They exclude public network latency, peak traffic and the proposed API. Repeat at a busier time with one waiting slot at normal priority and a dedicated service account before deciding on public checks.

## Private API trials

On 19 December 2026 in Boise (20 December, 05:40–05:44 UTC), the [staging trial](STAGING.md) exercised a standalone nginx 1.26.3 process, aiohttp 3.14.1, the broker and sandbox on the same Droplet. Both runs used normal priority, one running job and one waiting slot. The second raised the five-site HTTPS probe rate by 50%. This was synthetic load on a quiet server. Actual peak visitor traffic remains unmeasured.

| Measurement                           | Every 1.5 s per site | Every 1 s per site |
| ------------------------------------- | -------------------: | -----------------: |
| Playground verified                   |              0.929 s |            0.958 s |
| Unfinished proof open                 |              0.968 s |            1.021 s |
| Ledger verified                       |              2.321 s |            2.247 s |
| Faulty ledger rejected                |              2.273 s |            2.361 s |
| 16 deliveries verified                |             13.248 s |           12.700 s |
| 50 vending events verified            |             14.554 s |           12.921 s |
| Wait after disconnect                 |                 3 ms |               3 ms |
| Eight long jobs, two completion times |    14.140 / 27.170 s |  12.923 / 25.752 s |
| Longest wait for a completed job      |             14.108 s |           12.882 s |
| Six busy replies                      |             42–45 ms |           30–41 ms |
| Whole trial slice peak                |           120.01 MiB |         116.97 MiB |
| Lowest available host memory sampled  |              989 MiB |          1,033 MiB |

Both runs passed the isolation, progress streaming, cancellation, host, origin, cross-session, export and shutdown checks. There were no checker timeouts, swap-outs or memory limit events. The longest queue wait came within 0.892 s of the 15-second deadline. Do not assume that two long replays will always finish under heavier traffic.

### Origin latency during API trials

The same [five-site monitor and stop conditions](#effect-on-other-sites) covered 12 / 45 / 10 samples per site before, during and after the first test and 18 / 63 / 15 in the second. All 815 probes returned HTTP 200. Times below are medians in milliseconds.

| Site                      | First trial before / during / after | Higher rate before / during / after |
| ------------------------- | ----------------------------------- | ----------------------------------- |
| fable-mvp.fyi             | 8.64 / 11.98 / 7.99                 | 8.46 / 14.68 / 8.42                 |
| owneroperators.online     | 8.64 / 10.06 / 8.14                 | 8.16 / 13.25 / 8.08                 |
| rack.and.pinecone.website | 8.16 / 9.31 / 8.27                  | 7.97 / 14.86 / 7.94                 |
| tabs.pinecone.website     | 12.71 / 21.07 / 12.69               | 12.41 / 22.65 / 11.69               |
| signals.pinecone.website  | 11.05 / 20.44 / 10.26               | 10.79 / 19.39 / 9.59                |

The maximum increase in median latency was 10.24 ms for Tabs in the higher-rate trial. Both runs used the existing SSH account and temporary private sockets. Test processes exited and the temporary directory was removed. No public server configuration changed.

All 45 local tests passed. Separate ZIPs generated on macOS for playground, ledger, retry and vending were extracted in fresh directories on Linux with the matching release checker and libraries. AnTT admitted 2, 6, 26 and 24 declarations respectively with no holes or rejections. This exercised cross-platform relative paths using the prebuilt checker.

## Dedicated account trial

On 20 December 2026 the dedicated service started at 15:53 UTC. The first capacity request verified two declarations in 987 ms. Chrome connected through the SSH tunnel to the dedicated nginx socket and passed all four labs, including a rejected ledger, open proof, retry conflict and mid-stream cancellation. After downloading the playground archive, the test compared its model and relative mounts with the expected project. The local AnTT checker ran with caching disabled and admitted both declarations without holes. Simulated API failures left the recordings usable at all three browser widths.

The monitored burst began at 15:55 UTC. Eight simultaneous 50-event vending requests returned two verified results in 13.665 and 27.073 seconds. The second waited 13.642 seconds. The other six returned HTTP 503 with a busy result in 12–33 ms. Neither job timed out. After the burst no AnTT or Bubblewrap processes remained under the staging account.

The live job scope reported 50,000 CPU microseconds per 100,000, 384 MiB memory, zero swap and 64 tasks. The API service had a separate 192 MiB cap. No memory limit events appeared in the sampled scope or service. Available host memory stayed at or above 1,025 MiB in the samples and there was no swap-out.

| Site                      | Median ms before / during / after |
| ------------------------- | --------------------------------- |
| fable-mvp.fyi             | 8.89 / 16.00 / 9.32               |
| owneroperators.online     | 9.17 / 16.56 / 9.80               |
| rack.and.pinecone.website | 8.93 / 15.63 / 9.32               |
| tabs.pinecone.website     | 13.94 / 24.77 / 13.75             |
| signals.pinecone.website  | 11.70 / 19.86 / 11.43             |

The monitor sampled each of the five home pages every 1.5 seconds, with 12 baseline, 19 load and 10 recovery readings per site. All 205 probes returned HTTP 200. The largest increase in median response time was 10.83 ms on Tabs. This was a controlled burst. Actual visitor traffic volume was unknown.
