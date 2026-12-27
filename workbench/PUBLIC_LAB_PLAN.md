# Fable MVP public proof lab deployment plan

**20 December 2026 · Phase 2B public beta live**

**[Live verification is available in all four labs](https://fable-mvp.fyi/experiments/).** The [public checks](BENCHMARKS.md#public-beta-verification) passed after the corrected rollout. Keep one job running and one waiting until a measured peak trial confirms the impact on the shared host.

## Milestones

| Phase                           | Status                           | Scope                                                                                                        |
| ------------------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| 1 · Public site                 | Published in `6bb65d65e`         | Seven Hugo pages, including four walkthroughs, served over HTTPS by nginx.                                   |
| 2A · Interactive demonstrations | Published in `1539921e6`         | Browser controls replay recorded results. Visitors can inspect the AnTT source and proof results.            |
| 2B · Live verification          | Public beta live                 | Let visitors edit bounded inputs, request a fresh check, understand failures and download verified examples. |
| 2B · Guided challenges          | Public beta live in `66323b08c`   | Repair the parking and transfer rules. Predict how the bank and vending machine respond.                     |
| 2B · Dynamic counterexamples    | Public beta live                 | Evaluate edited rules on ten inputs after a proof rejection. Show the first mismatch and a hint.             |
| 2C · AI generation              | Proposed after live verification | Pilot RunPod for generation and repair, with human review of specifications and independent AnTT checks.     |

## Next steps for learning

The labs after these four are planned in the [curriculum](CURRICULUM.md), starting with machine integers.

The public challenges cover two recorded faulty expressions and four prediction questions. The [dynamic checks](site/README.md#guided-challenges) extend the two editors to custom rules. Next, have a first-time visitor try a repair, then compare a confirmed mismatch with a failed proof that passes every sample. Use their feedback to shape the recorded repair suggestions in step 3.

1. **Explain failures with counterexamples.** Start with the parking and transfer editors. Show the inputs, actual result, expected result and the promise that failed. With eight spaces and three cars, addition reports eleven free spaces. The contract requires free plus used to equal the larger of capacity and occupancy. Here 11 + 3 gives 14 instead of 8. A rejected proof alone does not establish a bug in the rule. Only show a counterexample when the submitted rule actually fails on the displayed inputs.
2. **Guide a repair.** Let visitors run a working case, introduce a mistake, inspect a failing case, change the rule themselves and verify their fix. Offer an optional hint, a way to start over and clear progress. In the replay labs, use predictions about duplicate payments and underpayment policies to teach what a contract covers. Keep recorded examples usable without the API. A successful example is evidence about one input. Only a fresh AnTT verdict can verify an edited rule.
3. **Pilot AI-assisted repair.** After the manual challenges work, start with a recorded suggestion. Compare the original rule and suggested edit side by side, explain the change and let the visitor decide whether to run it. Recheck every accepted edit independently. Follow the [inference pilot plan](#phase-2c--ai-generation-and-repair) before enabling a paid provider.
4. **Build from a plain-English request.** Start with the vending machine. Ask the visitor to resolve ambiguities such as keeping or refunding partial credit. Show the resulting contract for approval before generating a program, running AnTT and offering an export.

Before expanding access, watch a first-time visitor work through a challenge without coaching. Can they explain why a rule failed and how a passing example differs from a proof? In parallel, continue monitoring the shared host and complete the [peak traffic trial](STAGING.md#traffic-window) before promotion or higher limits.

## What shipped

The [live installer](deploy/live/README.md) publishes the Hugo beta and a supervised verification service. Visitors can replay the embedded [recordings](site/data/recordings.json) without submitting anything. The same-origin API accepts session, check and export requests. AI inference remains off. The [recordings-only deployment script](site/deploy.sh) maintains the separate fallback site.

All 33 workbench tests passed at the Phase 2A release. Browser checks passed on the published site at desktop and mobile widths. See the [site README](site/README.md) for recording, testing and deployment instructions and the [local workbench](README.md) for the full experiments.

| Experiment                                                       | Available now · 2A                                                                         | Live verification · 2B                                      | AI assistance · 2C                                                      |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------ | ----------------------------------------------------------- | ----------------------------------------------------------------------- |
| [Proof playground](site/content/experiments/playground/index.md) | Change parking occupancy and compare addition with subtraction.                            | Edit an expression, check it and export a passing proof.    | Ask the agent to repair it.                                             |
| [Bank ledger](site/content/experiments/ledger/index.md)          | Move the transfer amount across the overdraft boundary one cent at a time.                 | Change the transfer rule and check it against the contract. | Ask the agent to fix a broken rule.                                     |
| [Retry lab](site/content/experiments/retry/index.md)             | Compare two banks on lost replies, fresh IDs, delayed retries and conflicts.               | Edit and replay up to 16 deliveries.                        | Search for a counterexample.                                            |
| [Software factory](site/content/experiments/factory/index.md)    | Compare two underpayment policies and replay purchases, cancellations, jams and stockouts. | Operate a bundled machine and recheck its proof.            | Describe a machine, review the contract, approve the build and test it. |

Keep each walkthrough and its proof source readable without JavaScript. Keep the interactive recordings usable when live services are offline. Label recorded results with their model revision and distinguish them from fresh checks. Preserve the [explanation of proof scope and assumptions](site/content/how-it-works.md) and the local development workflow.

## Phase 2B · Live verification

### Host decision for private staging

The one-vCPU Droplet handled all four labs and correctly rejected the faulty ledger. The two trial slices peaked below 80 MiB. The [WSL trial](WORKER.md#debian-wsl-2-trial) reached 186.11 MiB, so retain the 384 MiB per-job cap. The Pi 5 cannot enforce the memory limit in its current configuration.

The main constraint is CPU time. Long checks took about 13 seconds each. In both eight-request bursts, two checks completed. Reducing the queue from four waiting slots to one let the other six callers know within 16 ms that the worker was busy. The worker and regression tests now use one waiting slot at normal priority.

| Resource                          | Private staging target  |
| --------------------------------- | ----------------------- |
| Active verification jobs          | 1                       |
| Waiting jobs                      | 1                       |
| CPU                               | 0.5 vCPU                |
| Memory, including child processes | 384 MiB per job         |
| Time per checker invocation       | 15 seconds              |
| Maximum queue wait / total time   | 15 seconds / 32 seconds |

The full API trials peaked at 120.01 MiB across nginx, API, broker, client and checker. All 815 HTTPS probes succeeded. Median origin latency rose by up to 10.24 ms. Six excess requests got busy responses within 45 ms. The slowest admitted request took 27.17 seconds. Keep the 12,500-delivery stress test outside the live queue.

### Private API implemented and tested

- A standalone nginx instance and aiohttp serve the four labs over private Unix sockets at `/api/`. Host and Origin checks, streaming, session quotas, shared peer limits and disconnect cancellation are in place.
- Each job uses the [isolated worker](WORKER.md), fixed templates and a fresh uncached check. Drafts expire with their session. Verified exports require a fresh check of the exact saved request. All four example archives passed independent Linux checks after transfer from macOS.
- The initial trials ran under the unprivileged SSH operator. The [dedicated account](STAGING.md#dedicated-account) now runs the private API and checker. Each service launch expires after two hours. Production uses a separate permanent service and nginx routes.

### Browser controls tested on 20 December

The staging and live builds add a restricted rule and proof editor for playground and ledger, an editable payment list for retry, and policy and sequence controls for vending. The recordings-only Hugo environment named `production` omits the editor and its assets. The [browser test](site/check_preview.py) exercised open and rejected proofs, verified work, ZIP download, invalidation on edit, a retry conflict, streaming and cancellation. Simulated busy, expired and offline responses left the recordings usable at 1280, 390 and 320 pixels. The separate production suite also passed at all three widths with no API calls.

### Dedicated account verified

The dedicated account passed the browser suite, including a fresh ZIP download checked independently on the Mac. The former operator-owned instance is stopped. During the [monitored burst](BENCHMARKS.md#dedicated-account-trial), two long requests completed and six returned busy within 33 ms. The five sites returned 205 successful responses. Median latency rose by up to 10.83 ms and recovered after the trial.

The [15-minute run](BENCHMARKS.md#sustained-dedicated-trial) verified 45 checks, recovered after cancellation and passed 1,010 origin probes. The largest median increase was 4.92 ms. The queued replay waited 13.722 seconds against a 15-second limit. Keep one running job and one waiting. [All ten nginx logs](BENCHMARKS.md#traffic-coverage) recorded 592 other requests with zero HTTP 5xx responses. This exceeded the median of 213 and fell below the proposed peak threshold of 2,321.

### Public beta rollout

1. Activation completed on 20 December. The dedicated service passed its automatic restart check, Chrome exercised the public labs and the local checker accepted a fresh download. All five monitored HTTPS origins responded successfully.
2. Keep the [research limitations](../README.md#security-considerations) visible. Accept bounded examples only. Production has a separate locked account, a single running job and a single waiting job. The public proxy restricts per-IP requests, sessions and concurrency. AI generation stays off. [Restore recordings](deploy/live/README.md#observe-and-roll-back) if service quality suffers.
3. Before increasing usage, measure a 15-minute busy window between 6 and 7 a.m. Boise time, the busiest hour by median count. Compare the complete request volume with the prior two weeks' 90th percentile. Check errors before, during and after the trial. Avoid overlapping worker pools. If the worker causes timeouts, site errors or sustained latency increases, evaluate a separate CPU worker.

**Release criteria.** Independent sessions cannot read or alter each other's work. A visitor can edit an example, see a fresh verdict and independently check a passing download. The static labs remain usable with the API disabled.

## Phase 2C · AI generation and repair

Start with recorded provider responses, then run an invite-only pilot with synthetic prompts. Keep local Ollama for development. The model, budget and access limits below are proposals for review before paid testing.

| Decision | Proposed starting point                                                                                                                                  |
| -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Provider | Confirm [RunPod availability and pricing](https://docs.runpod.io/model-apis/reference) for GLM-5.3 before any paid trial.                                |
| Spending | Cap inference at $2 per day across the lab and five AI runs per visitor per day. A factory run includes drafting, review and up to three build attempts. |
| Privacy  | Explain what leaves the server before each AI workflow. Send only the required task data. No prompt logging or saved user projects by default.           |

- Add a provider interface for proof repair, counterexample searches and factory calls. Use a server-held key, one approved model and a fixed destination. Validate every response against the restricted grammar. Queue inference separately and release the checker while waiting for the provider.
- For the factory, turn an English request into a proposed specification. Ask a person to resolve ambiguities and approve the exact rules before generation. Bind review, approval, build and export to that session and specification. Invalidate stale approvals. Only AnTT can establish a verified result.
- Reserve the maximum estimated charge before each call, including retries. Use a durable counter so concurrency and restarts cannot reset the budget. Count ambiguous timeouts conservatively. Disable generation if usage cannot be bounded.
- Test the default machine, reversed refund policies, an unsupported requirement, a ledger repair and a retry counterexample. Compare with local Ollama. Measure schema compliance, latency, retries, reasoning tokens and cost per completed experiment.

**Release criteria.** Each workflow completes, malformed responses fail safely and stale approvals cannot authorize a build. Simulated provider outages and exhausted quotas leave manual checks usable. Review costs, reliability and provider data handling before considering anonymous AI access.

## Staging and rollback for both live services

Stage each service privately under a separate service account. Record baseline memory, swap activity and response times for existing sites. Run the workbench suite and browser checks, then repeat the burst test while watching the other sites. Check keyboard and mobile flows, recorded verdicts and the fallback with live services disabled.

Enable verification and inference independently. Monitor queue depth, failures, resource use and AI spend without retaining submitted text. Disable inference on cost or provider problems. On memory pressure or degraded site latency, stop admitting verification jobs and drain the queue. Retain the previous static release and nginx configuration for rollback.

The next review covers performance during peak traffic and any service errors. Paid inference and AI access remain separate decisions.
