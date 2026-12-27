# Fable MVP curriculum plan

**26 December 2026 · Draft**

The [four published labs](site/content/experiments/) teach one idea each: a counterexample disproves a rule, a contract states the rule, a proof covers every input, and a person still decides what the rule should be. Every page also states the same limit. The proofs use AnTT's whole numbers and say nothing about machine integers or the compiled program.

The next track takes that limit seriously. Each new lab starts where the previous page's fine print stops, and moves one step closer to the bytes a processor runs. The first lab needs only AnTT. The later ones use code from [`rattle/examples/`](../rattle/examples/) and [`rattle/tests/programs/`](../rattle/tests/programs/) that Anthropic has already written and proved.

## Arc

| #   | Lab                   | Question                                        | Idea it adds                                                 | Source                                 | Needs                        | Live checks       |
| --- | --------------------- | ----------------------------------------------- | ------------------------------------------------------------ | -------------------------------------- | ---------------------------- | ----------------- |
| 1–4 | Published             | Counting, transfers, retries, vending           | Counterexamples, contracts, invariants, human-approved rules | `workbench/`                           | AnTT                         | Yes               |
| 5   | **Machine numbers**   | Can a deposit make you poor?                    | Fixed-width integers wrap. Who has to prove a value fits?    | New, beside `workbench/ledger/`        | AnTT                         | Yes               |
| 6   | **Verified compiler** | Can a compiler prove it compiled you correctly? | A proof can reach the x86 executable.                        | `rattle/examples/exprc`                | Rattle compiler, x86 model   | No, recorded only |
| 7   | **Correct rounding**  | Is your calculator lying?                       | A proof can search for its own hard cases.                   | `rattle/examples/rounding`             | Rattle core specs, see below | No, recorded only |
| 8   | **Two threads**       | Can two threads take turns without a referee?   | Shared memory, interleavings and ownership.                  | `rattle/tests/programs/dekker`         | Rattle compiler              | No, recorded only |
| -   | Feature, not a lab    | How far does this go?                           | Proofs at scale: assembly and floating point.                | `examples/zlib`, `examples/ray_tracer` | Rattle compiler              | No                |

Labs 5 to 8 form a second section, **From math to machines**, after the factory. Lab 5 could sit after the ledger instead, since it reuses that story. But the ledger already leads into the retry lab, and a separate section keeps the first four in their tested order.

## Principles carried over

These come from the current site and the [deployment plan](PUBLIC_LAB_PLAN.md). New labs follow them unless a lab says otherwise.

- **One question, one counterexample.** Each page opens with a concrete input that breaks the naive program, in dollars or other everyday units.
- **Readable without JavaScript.** The walkthrough, the table of outcomes and the proof source work as plain HTML. Interactive replays are additions.
- **Recorded first.** Every interactive result is recorded before publication and labeled with its model revision. Fresh checks are labeled as fresh.
- **A "What the proof covers" section.** It states what is proved, what is assumed and what is left open. The open question can lead into the next lab.
- **Annotated source.** Every listing gets walkthrough comments in [`annotations.yaml`](site/data/annotations.yaml), and each rejected variant gets a concrete counterexample.
- **Honest attribution.** Labs 6 to 8 show Anthropic's code and proofs, not ours. Link to the source, keep the Apache-2.0 notices and keep the footer's "Unofficial; not affiliated with Anthropic."

## Lab 5 · Machine numbers

**Question:** Can a deposit make you poor?

### Story

A gift card stores its balance in 16 bits of cents, so the most it can hold is **$655.35**. Ines has $655.00 on it and adds $1.00. A program that wraps around at 2¹⁶ leaves her with **$0.64**. Her dollar went in, and $655.36 came out.

The same thing happens to a 32-bit account at $42,949,672.95. The gift card makes the edge reachable with a slider. The proofs hold for every width, so the page can show 16 bits and state the theorem for any width w.

### One bug, three fixes

The visitor compares the wrapping rule with three fixes, like the factory's underpayment policies.

| Rule         | $655.00 + $1.00                           | Its own proof    | Ledger total across a transfer          |
| ------------ | ----------------------------------------- | ---------------- | --------------------------------------- |
| Wrapping     | $0.64                                     | Passes as stated | Fails: the total drops by $655.36       |
| Saturating   | $655.35, 65 cents vanish                  | Passes           | Fails: money disappears at the cap      |
| Checked      | Declined, balance unchanged               | Passes           | Holds                                   |
| Precondition | Not callable without a proof that it fits | Passes           | Holds, and the caller carries the proof |

The two lessons:

1. **A proof of the wrong rule still passes.** Wrapping and saturating each satisfy a contract that describes them exactly. Only the ledger's conservation rule rejects them. This is the playground's "subtraction stops at zero," turning harmful in a new setting.
2. **Someone has to prove the value fits.** Checked addition proves it at run time and can fail. A precondition moves the proof to the caller, which is how Rattle's `Vec::at` skips its bounds check (see the [Rattle README](../README.md#overview)).

### Model

`workbench/overflow/Lib.antt` models a w-bit value as a whole number below `2 ^ w` and defines wrapping as `% 2 ^ w`. It uses `native` (`DivMod`, powers) and needs no Rattle libraries, so it runs in the existing live checker. The page must say that this is a model of machine arithmetic, not Rattle's own integers.

Proposed statements, all for every width `w` and all balances below `2 ^ w`:

- `wrapping_deposit` returns `(balance + amount) % 2 ^ w`. Proved, and it is the bug.
- `saturating_deposit` returns `min (balance + amount) (2 ^ w - 1)`. Proved, and it loses money.
- `checked_deposit` accepts exactly when `balance + amount < 2 ^ w` and then adds. Otherwise it leaves the balance unchanged.
- `transfer` built on checked arithmetic preserves the two balances' total and keeps both below `2 ^ w`.
- A `transfer` variant that takes a proof of `receiver + amount < 2 ^ w` as an argument, to show the precondition style.
- Rejected: conservation for transfers built on wrapping and on saturating addition, each with a recorded counterexample at w = 16.

Open: whether Rattle's core library specs for `u16` and `u32` can be mounted beside the workbench without the compiler. If they can, the page can say that the model matches Rattle's own definitions. Until then, it doesn't claim that.

### Files

Follow the [site README](site/README.md#record-and-test) checklist: change the recorder, the partial, the script and the browser checks together.

- `workbench/overflow/Lib.antt`, `antt-project.json`
- `workbench/tasks.py` (`TASKS["overflow"]`), `workbench/record.py` (a recorder that checks every recorded value against an independent Python replay)
- `site/content/experiments/overflow/index.md` (weight 5) and a new section heading on `/experiments/`
- `site/themes/proof-lab/layouts/_partials/labs/overflow.html`, `assets/labs/overflow.js`, an illustration for the experiment ID
- `site/data/annotations.yaml` entries for each listing
- `site/check.py`, `check_preview.py`, `check_outage.py`: add `overflow` to the page lists and cover the slider, the three rules and the challenge
- Guided challenge: repair the wrapping transfer, as in the ledger challenge
- `site/deploy.sh` required-file list, `site/static/llms.txt`, and the four-lab wording on the home page, the experiments index and `PUBLIC_LAB_PLAN.md`

### Done when

- AnTT accepts every proved statement and rejects both faulty conservation claims. The recorder agrees with the Python replay at every recorded point.
- The page reads correctly without JavaScript, at 320, 390 and 1280 pixels.
- `check.py`, `check_preview.py` and `check_outage.py` pass, locally and against staging.
- A live check of the checked transfer stays within the current job limits (one job, 384 MiB, 15 seconds).

## Labs 6 to 8 · From Anthropic's examples

### What they need

The full compiler needs x86-64 Linux with AVX2, 32 GiB of memory and four to six hours to bootstrap ([Rattle README](../rattle/README.md#building-from-source)). The Apple Silicon Mac and the one-vCPU droplet can't build it. Plan one rented x86 build machine, recorded once per release. No lab in this group gets live checks: the proofs take minutes of CPU time, and the live checker allows 15 seconds.

Before writing any page, build each example and record:

- the commands, timings and checker versions
- the exact theorem text shown on the page
- the inputs and outputs the page will replay

Don't paraphrase a theorem from a README. Quote it from the source and link to it.

### Lab 6 · Verified compiler (`examples/exprc`)

- **Story:** `1 2 add 7 mul neg` compiles to an x86 Linux executable that prints `-21`. The proof says the executable prints what the interpreter computes, for every expression in the language.
- **Interaction:** pick from recorded expressions. Show the stack program, the generated instructions and the printed result side by side.
- **Counterexample:** a deliberately miscompiled operator, such as a swapped subtraction, and the expression that exposes it. Record it by changing one case in a copy, not the shipped example.
- **Covers:** the generated executable, against the formal x86 model. **Leaves open:** the frontend from Rattle source to MIR is trusted, and the x86 model is a model of the processor. Say both, linking to the [threat model](../rattle/docs/THREAT_MODEL.md).
- **Bridge from lab 5:** the language uses 64-bit integers, so overflow is now part of the meaning, not a bug.

### Lab 7 · Correct rounding (`examples/rounding`)

- **Story:** for 17 `f32` functions, the result is proved to be the float nearest the true value for every argument. The usual method misses at 31 arguments, and the proof shows there are no others by searching as it checks.
- **Interaction:** a number line that zooms in on one recorded miss, showing the true value, the tie and both neighboring floats.
- **Covers:** each named function, for every argument (sin, cos and tan up to 6.5). **Leaves open:** larger angles get a weaker claim.
- **To find out first:** whether the proofs check with AnTT and the Rattle core specs alone, without the compiler. If they do, this lab can be recorded on the Mac.

### Lab 8 · Two threads (`tests/programs/dekker`)

- **Story:** two threads share a room with two flags and no lock. Dekker's protocol lets only one in at a time.
- **Interaction:** step through interleavings. A faulty variant that checks before raising its flag lets both threads in.
- **Covers:** mutual exclusion over Rattle's atomics. **Leaves open:** progress. Say whether the proof shows that a waiting thread eventually enters, after reading the specs.
- **Risk:** the specs use ownership logic (shares, ghost state). Plan the explanation before the page. This lab may need its own short "How it works" section.

### Feature · How far does this go?

A closing page, not a lab. zlib is proved down to the x86 executable, including a variant with hand-written AVX-512 assembly. The ray tracer is proved against an idealized renderer and runs at roughly Embree's speed. Show the recorded images and benchmark numbers from the build machine, with links. No interaction.

## Order of work

1. **Lab 5**, now. It needs no new infrastructure.
2. **Find out about lab 7's dependencies** on the Mac. If it checks without the compiler, build it next.
3. **Rent the build machine**, bootstrap the compiler and record exprc, Dekker, zlib and the ray tracer in one session. Note the cost and keep the image so the recording can be repeated.
4. **Labs 6 and 8**, then the closing feature.

After each lab, watch a first-time visitor try it without coaching, as in the [deployment plan](PUBLIC_LAB_PLAN.md#next-steps-for-learning). Can they say what was proved and what was not?
