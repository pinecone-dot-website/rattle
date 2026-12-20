# Site audit, 2026-12-20

Review of the Fable MVP site (content, theme, a fresh `hugo --minify --panicOnWarning` build,
the recorded screenshots, and the live checker's sandbox). The build was clean and every dollar
figure on the four experiment pages checks out. These are the items to fix.

## Fix

- [ ] **The playground shows a false equation.** With the subtraction formula and more cars
      than spaces, the result line reads `8 − 12 = 0`, a false equation on a site about correct
      math. It's built at `themes/proof-lab/assets/labs/playground.js:19`. Show the rule instead: `8 ∸ 12 = 0`, or
      `8 − 12 → 0 (stops at zero)`. Check that `check.py` doesn't assert on the old string.
- [ ] **The repo's only remote is `anthropics/rattle`.** Branch `codex/public-lab-deployment`
      is 14 commits ahead and unpushed, with no tracking branch. Add your own fork as a remote and
      set the branch to track it before any `git push`.
- [ ] **The name invites confusion with Anthropic.** "Fable" is a Claude model name, and this
      site is about Anthropic's verifier. With "Independent research lab" in the footer, a skimmer
      can read it as official. Add a plain "Unofficial; not affiliated with Anthropic" line, for
      example in the footer of `themes/proof-lab/layouts/baseof.html` beside the AnTT link.
- [ ] **The name also collides with the séance app.** "Fable MVP" and fable-mvp.fyi were the
      plan for the séance app in `~/Documents/web/fable-mvp`. Decide which project keeps the name
      and the domain.
- [ ] **The playground mixes metaphors.** `content/experiments/playground/index.md:8` opens with
      "A buffer is a temporary storage area", the title says "slots", and the rest of the page is
      parking spaces. Cut the buffer sentence and consider renaming the question to
      "How many spaces are free?" so it matches the rest.

## Before the next deploy

- [ ] The work in progress (`challenge.js`, `live.css`, `live.js`, `labs/live.html`, `../agent.py`,
      `../verification.py`, `../worker.py`) hasn't been committed. The live beta runs the committed
      version. Rerun `check.py`, `check_preview.py` and `check_outage.py` after it lands.
- [ ] Rebuild and recapture `screenshots/` after the playground fix. The current set is from
      2026-12-19/20.

## Later

- [ ] `static/.well-known/security.txt` expires 2027-12-01.
- [ ] Once the site is cleared for linking, link the vending machine experiment from section 5 of
      the deep dive "All 282 Notes Could Be Wrong" (ericeaglstun-ai repo). Its closing line
      ("You still have to decide whether the rules express what you meant") makes the same
      argument.

## Checked and fine

- All the arithmetic: the 75¢ overdraft, the $70.00 double charge, the $5.25 fresh-ID payment,
  and free + occupied = max(capacity, occupancy).
- Live checker hardening: submissions are capped at 256 characters and allowlisted (no comments,
  declarations, or tactics beyond `omega`/`grind`/`grind_qf`/`refl`). Checks run under bubblewrap
  (`--unshare-all`, no network, read-only binds), inside a cgroup capped at 384 MB, 64 processes,
  50% CPU and 24 s, which the launcher verifies. The allowlist also shuts out the custom-axiom and
  tactic tricks that Rattle's threat model says can verify a false contract.
- `.env` is gitignored.
