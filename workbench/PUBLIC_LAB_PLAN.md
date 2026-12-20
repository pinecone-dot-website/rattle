# Public proof lab deployment plan

**Draft for review · 19 December 2026**

Base revision `233987c86`. This proposal covers the [existing experiments](README.md). Implementation, paid testing and deployment are pending review.

## Recommendation

Start with recorded, interactive examples on the existing DigitalOcean Droplet. Enable live AnTT checks only after a constrained Linux trial. Add RunPod inference last, with a separate spending limit and off switch. Visitors should always be able to explore a successful proof and a rejected change, even when both services are offline.

### Decisions for review

| Decision | Proposed starting point |
| --- | --- |
| Audience | Public examples and manual checks. Invite-only AI pilot, then anonymous access if costs and reliability hold up. |
| Hosting | Existing nginx, one small Python API process and one isolated verification worker. No Droplet resize or dedicated GPU. Choose a subdomain before staging. |
| Inference | Pilot RunPod's hosted GLM-5.3 with synthetic prompts. Keep local Ollama for development. |
| Spending | Start with a $2 daily inference budget across the lab and five AI runs per visitor per day. A factory run includes draft, review and up to three build attempts. |
| Privacy | Explain what leaves the server before each AI workflow. No prompt logging or saved user projects by default. |

## What a visitor can do

| Experiment | Always available | With live verification | With RunPod and verification |
| --- | --- | --- | --- |
| Proof playground | Step through a failed and corrected proof | Edit an expression, recheck it and export a passing proof | Ask the agent to repair it |
| Bank ledger | Replay a transfer and an overdraft | Try amounts and change the transfer rule | Ask the agent to fix a broken rule |
| Retry lab | Compare duplicate, conflicting and delayed requests | Edit and replay a bounded sequence | Search for a counterexample |
| Software factory | Inspect a complete Water and Tea example and three rejected faults | Operate a bundled machine and recheck its proof | Describe a machine, review the contract, approve the build and test it |

Label recorded results with their revision and distinguish them from fresh kernel verdicts. Include a short explanation of what the theorem covers, the trusted native arithmetic and the gap between an English request and its formal specification. Describe these as AnTT research experiments. Keep the current local workflow available.

## Where work runs

1. **nginx** serves the homepage, static labs and recorded examples over HTTPS. Only the lab API is proxied to loopback. Preserve streamed progress and use explicit public host and origin checks.
2. **The API** validates requests, owns fixed templates and coordinates two independent queues. Bind review, approval, build and export to the visitor's session and exact specification. Expire inactive sessions and cap their size. A restart may discard drafts. Make that visible to visitors.
3. **RunPod** receives only the task data needed for each AI step. Use a server-held key, one approved model and a fixed destination. Validate every response against the existing restricted grammar. Releasing the checker while waiting for inference keeps manual checks available.
4. **AnTT** runs in a fresh, unprivileged sandbox per job. Give it read-only libraries, private temporary storage, no network, no credentials and no shared caches. Keep the existing no-cache kernel checks and fresh verification on export. A timeout, crash or incomplete report produces no verified result.

## Delivery sequence and release criteria

### 1. Establish the resource budget

The shared Droplet has one vCPU and 2 GB RAM. A spot check found 1,170 MiB available. Local Mac debug checks peaked at roughly 69–154 MiB across the ledger, retry and vending examples. These measurements do not establish Linux capacity.

- Build a pinned x86-64 Linux release of AnTT off-host. Package its matching libraries, including symlink targets, and test the exported project on a clean machine. Replace checkout-specific paths in public downloads with reproducible setup instructions or portable mounts.
- Test in a constrained Linux environment first. Start with one active job, four queued jobs, half a CPU, 384 MiB for the worker and its children, and 15 seconds per checker invocation. Bound the entire request, output, process count and temporary disk use. AnTT's own value limit does not cap process memory.
- Exercise all labs, including 16 deliveries, a 50-event vending replay, failed proofs and simultaneous requests. Keep the 12,500-delivery stress demo recorded initially. Measure peak memory, queue delay, completion time and timeouts.

**Proceed when** all supported examples pass within limits, faulty versions fail, and overload returns a clear busy response. If the worker cannot fit, keep the site in recorded mode and evaluate a separate CPU worker.

### 2. Publishable examples and isolated verification

- Add the homepage, recorded walkthroughs and independent service switches. Replace the local development HTTP server for public use. Keep the verifier unreachable from the internet.
- Retain fixed imports, declarations, tactics and input limits. Accept no uploaded projects, arbitrary source files, shell commands or client-selected model URLs. Limit requests per session and IP. Keep raw errors and server paths out of responses.
- Test cross-session access, stale approvals, queue saturation, aborted jobs and worker termination. Review the [upstream research warnings](../README.md#security-considerations) before enabling public input.

**Proceed when** the site works with both services disabled, independent sessions cannot read or alter each other's work, and failed jobs leave no processes or files behind.

### 3. Pilot RunPod inference

- Add a provider interface for the proof, adversary and factory calls. Test with recorded responses first. Confirm [RunPod model availability and pricing](https://docs.runpod.io/model-apis/reference) before any paid trial. Measure schema compliance, latency, retries, reasoning tokens and cost per completed experiment.
- Reserve the maximum estimated charge before each call, including retries. Use a small durable local counter so concurrent requests and restarts cannot reset the budget. Count ambiguous timeouts conservatively. Disable generation if usage cannot be bounded. Keep verification available.
- Start with synthetic requests covering the default machine, reversed refund policies, an unsupported requirement, a ledger repair and a retry counterexample. Compare outcomes with local Ollama. A reviewer suggestion is advisory. A model can never mark a result verified or bypass human approval.

**Proceed when** the pilot can complete each workflow, malformed responses fail safely, and simulated provider outages and exhausted quotas leave the manual labs usable. Review pilot costs and provider data handling before opening anonymous access.

### 4. Stage, observe and roll back

Use a separate nginx site and service account. Record baseline memory, swap activity and response times for existing sites. Stage privately, run the workbench suite and browser flows, then repeat the burst test while watching the other sites. Monitor queue depth, failures, resource use and AI spend without retaining submitted text.

Launch recorded examples first, then enable each live service independently after its checks pass. Disable inference on cost or provider problems. Disable the worker and drain its queue on resource pressure or degraded site latency. Retain the previous static release and nginx configuration for rollback.

## Scope of the next review

Once the direction is approved, start with the off-host Linux benchmark and report the measured limits before choosing production settings. Leave DNS, live server changes, paid requests and public launch for separate approval.
