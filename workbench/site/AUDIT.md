# Site audit, 2026-12-20

Review of the Fable MVP site (content, theme, a fresh `hugo --minify --panicOnWarning` build,
the recorded screenshots, and the live checker's sandbox). The build was clean and every dollar
figure on the four experiment pages checks out. These are the items to fix.

## Fix

- [x] **The playground explains overcapacity in two steps.** It shows ordinary subtraction
      (`8 − 12 = −4`), then the parking rule (`0 free spaces`). The browser checks cover every
      over-capacity slider value, the full lot and switching back to addition.
- [x] **The fork is configured as `origin`.** `origin` points to `pinecone-dot-website/rattle`
      and `upstream` points to `anthropics/rattle`. The deployment branch was pushed to the fork
      and merged into `main` in [PR #1](https://github.com/pinecone-dot-website/rattle/pull/1).
- [x] **The footer clarifies the site's affiliation.** It says "Unofficial; not affiliated with
      Anthropic" and links [a rack & pinecone concern](https://rack.and.pinecone.website/).
- [x] **The two Fable MVP projects use separate domains.** The proof lab stays at
      [fable-mvp.fyi](https://fable-mvp.fyi/). The séance app is live at
      [fable-mvp.tech](https://fable-mvp.tech/).
- [x] **The playground uses one example throughout.** The question and walkthrough use parking
      spaces. The closing section applies the same arithmetic to a memory buffer.

## Before the next deploy

- [ ] The work in progress (`challenge.js`, `live.css`, `live.js`, `labs/live.html`, `../agent.py`,
      `../verification.py`, `../worker.py`) hasn't been committed. The live beta runs the committed
      version. Rerun `check.py`, `check_preview.py` and `check_outage.py` after it lands.
- [x] Rebuilt the site and refreshed `screenshots/` after the playground fix at 1280, 390 and
      320 pixels.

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
