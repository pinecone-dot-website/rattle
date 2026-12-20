# Public proof lab deployment plan

**Draft for review · 19 December 2026**

Base revision `233987c86`. This proposal covers the [existing experiments](README.md). Implementation, paid testing and deployment are pending review.

## Recommendation

Build the public site with Hugo Extended. Give each experiment its own page with a question, a worked example and a clear account of what the proof guarantees. Publish those pages and recorded walkthroughs on the existing DigitalOcean Droplet first. Enable live AnTT checks only after a constrained Linux trial. Add RunPod inference last, with a separate spending limit and off switch.

### Decisions for review

| Decision | Proposed starting point |
| --- | --- |
| Audience | Public examples and manual checks. Invite-only AI pilot, then anonymous access if costs and reliability hold up. |
| Hosting | Existing nginx, one small Python API process and one isolated verification worker. No Droplet resize or dedicated GPU. Choose a subdomain before staging. |
| Inference | Pilot RunPod's hosted GLM-5.3 with synthetic prompts. Keep local Ollama for development. |
| Spending | Start with a $2 daily inference budget across the lab and five AI runs per visitor per day. A factory run includes draft, review and up to three build attempts. |
| Privacy | Explain what leaves the server before each AI workflow. No prompt logging or saved user projects by default. |

## Hugo site structure

Proposed location within the repository

```text
workbench/site/
├── hugo.toml
├── archetypes/experiments.md         # Writing guide for each new experiment
├── content/
│   ├── _index.md                     # Homepage and suggested starting point
│   ├── how-it-works.md               # From an English request to a checked proof
│   └── experiments/
│       ├── _index.md                 # Experiment directory
│       ├── playground/index.md
│       ├── ledger/index.md
│       ├── retry/index.md
│       └── factory/index.md
├── data/recordings/                  # Reviewed examples with source revisions
├── themes/proof-lab/                 # Custom layouts, navigation, styles and scripts
└── static/.well-known/security.txt
```

Use Markdown for the explanations. Give each page a title, summary, reading order and stable experiment ID in its front matter. Generate the homepage cards, index and next-experiment links from those fields. A shared experiment template pairs the explanation with the matching recording and loads only the controls that page needs. Reuse the workbench's browser code where possible and preserve the local server's existing routes.

Build Hugo off the Droplet. Publish only the generated site to nginx. Keep the Python service behind `/api/` on the same domain. Visitors should be able to read the full examples as HTML with JavaScript disabled. With JavaScript enabled they can step through recordings even if the API is unavailable. Add Open Graph and Twitter card metadata for each page and confirm the security contact before launch.

## Draft visitor guide

### Home · Can we prove that AI-generated code works?

An AI can suggest a program and a proof. You decide what the program should do. We write that rule precisely enough for a proof checker called AnTT to check the reasoning. Try breaking a rule below, then see what it takes to fix it.

Start with the **proof playground**. Each experiment adds a question the previous one leaves open. The **How it works** page will explain the difference between testing one example and proving a rule for every allowed input. It will also explain why a rejected proof can mean the reasoning is incomplete, even when the code is right.

### 1. Proof playground · How many slots are free?

A buffer is a temporary storage area. Give it eight slots and fill three. The starting program adds the two numbers and reports eleven free slots. You can spot the mistake without reading any code.

**Try it.** Change addition to subtraction. Five slots are free. Now try a report of ten occupied slots in a buffer of eight. Our rule says to return zero when usage exceeds capacity. In the arithmetic used here, subtraction stops at zero.

**What the proof covers.** AnTT checks that the corrected formula returns the right count for every pair of nonnegative whole numbers. The proof makes no claim about the accuracy of the usage report. Two more exercises ask you to cap a number at 255 and to find the fewest eight-byte packets needed for a message.

### 2. Bank ledger · Can a transfer create money?

Ines has $120.50 and Tomas has $30.00. Send $25.25 from Ines to Tomas. Their balances become $95.25 and $55.25. Together they still have $150.50.

**Try it.** Ask Tomas to send $56.00 back. The correct program declines and leaves both balances alone. The broken version credits Ines the full $56.00 while Tomas's balance stops at zero. It just created 75 cents.

**What the proof covers.** Every funded transfer moves exactly the requested amount. Every overdraft leaves both balances unchanged. The total stays constant in both cases. The proof covers one transfer at a time. What if a payment request arrives twice?

### 3. Retry lab · Should a declined payment succeed on retry?

Start again with $30.00 in Tomas's account. He tries to send $50.00 and the bank declines. A payment of $25.25 arrives, so he now has enough money. His phone missed the first reply and sends the original request again.

**Try it.** Replay the same request ID. The bank returns the original decline. Give the payment a new ID and it can succeed. Change the amount while reusing the original ID and the bank reports a conflict. Watch how a faulty system can preserve the total yet still charge someone twice.

**What the proof covers.** With requests handled one at a time and receipts kept permanently, repeating a request cannot move money again. This holds even after any number of intervening requests. The proof assumes the receipts survive. It does not establish that a real database retains them through a crash.

### 4. Software factory · Did the AI build the machine you meant?

Ask for a machine that sells water for 75 cents and tea for $1.25. Put in a quarter and choose water. Should the machine keep the quarter while you find more coins, or return it immediately? Either answer can be correct. Your request left a choice open.

**Try it.** Inspect the AI's proposed rules and the reviewer's question. Choose what happens on underpayment, then approve the rules. In a fresh sale, pay $1.00 for water and collect 25 cents in change. Repeat with a jam and expect the full dollar back. See which proof fails when a faulty version keeps the refund.

**What the proof covers.** The AI selects from a limited set of vending-machine operations. AnTT checks the approved rules for sales, stock and refunds. After any finite sequence of actions, every cent inserted is still in credit, returned to a customer or earned in sales. The model assumes reliable jam detection and exact change. Only you can judge whether the approved rules match your intent.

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

### 2. Hugo site and isolated verification

- Scaffold the Hugo site and custom theme. Review the four walkthroughs as static pages before connecting live controls. Each page should let a first-time visitor predict an outcome, see the result and name one limit of the proof.
- Check the generated navigation, per-page sharing metadata, security contact file and mobile and keyboard flows. Compare every displayed amount, rule and recorded verdict against the pinned examples. Show the formal statement and source on demand.
- Add independent service switches. Replace the local development HTTP server for public use. Keep the verifier unreachable from the internet.
- Retain fixed imports, declarations, tactics and input limits. Accept no uploaded projects, arbitrary source files, shell commands or client-selected model URLs. Limit requests per session and IP. Keep raw errors and server paths out of responses.
- Test cross-session access, stale approvals, queue saturation, aborted jobs and worker termination. Review the [upstream research warnings](../README.md#security-considerations) before enabling public input.

**Proceed when** a clean Hugo build serves all four walkthroughs without the API, the explanations remain readable without JavaScript, independent sessions cannot read or alter each other's work, and failed jobs leave no processes or files behind.

### 3. Pilot RunPod inference

- Add a provider interface for the proof, adversary and factory calls. Test with recorded responses first. Confirm [RunPod model availability and pricing](https://docs.runpod.io/model-apis/reference) before any paid trial. Measure schema compliance, latency, retries, reasoning tokens and cost per completed experiment.
- Reserve the maximum estimated charge before each call, including retries. Use a small durable local counter so concurrent requests and restarts cannot reset the budget. Count ambiguous timeouts conservatively. Disable generation if usage cannot be bounded. Keep verification available.
- Start with synthetic requests covering the default machine, reversed refund policies, an unsupported requirement, a ledger repair and a retry counterexample. Compare outcomes with local Ollama. A reviewer suggestion is advisory. A model can never mark a result verified or bypass human approval.

**Proceed when** the pilot can complete each workflow, malformed responses fail safely, and simulated provider outages and exhausted quotas leave the manual labs usable. Review pilot costs and provider data handling before opening anonymous access.

### 4. Stage, observe and roll back

Use a separate nginx site and service account. Record baseline memory, swap activity and response times for existing sites. Stage privately, run the workbench suite and browser flows, then repeat the burst test while watching the other sites. Monitor queue depth, failures, resource use and AI spend without retaining submitted text.

Launch recorded examples first, then enable each live service independently after its checks pass. Disable inference on cost or provider problems. Disable the worker and drain its queue on resource pressure or degraded site latency. Retain the previous static release and nginx configuration for rollback.

## Scope of the next review

Review the proposed Hugo structure and visitor guide first. Once approved, the static Hugo prototype and off-host Linux benchmark can proceed independently. Review the rendered pages and measured limits before connecting live services. Leave DNS, live server changes, paid requests and public launch for separate approval.
