# Fable MVP

[The site](https://fable-mvp.fyi/) serves Hugo pages with recorded [workbench](../README.md) examples. Reading the walkthroughs and opening the proof source works without JavaScript. The live beta adds a same-origin verification API. The private preview uses a separate SSH tunnel.

## Record and test

The checked-in `data/recordings.json` lets Hugo build offline. Regenerate it after changing a model or scenario with `python3 ../record.py` from this directory. Use the [workbench setup](../README.md#run-locally) to build AnTT first. Deployments regenerate the file locally before building Hugo. A failed check stops publication.

- Retry histories come from AnTT and must agree with the independent Python replay. The deliberately faulty banks are Python controls.
- The ledger and parking examples evaluate both implementations with AnTT. Only the reference implementation has an accepted proof. The faulty functions are evaluated separately from the rejected theorem.
- Each vending step comes from evaluating the recorded sequence from the initial state. The recorder checks both underpayment policies and requires three faulty variants to fail.

The model revision identifies the last commit touching the workbench models or AnTT sources. It does not attest to a particular checker binary. Each experiment embeds its own data and loads a fingerprinted script. To add a scenario, update the recorder, the corresponding partial in `themes/proof-lab/layouts/_partials/labs/`, its script in `themes/proof-lab/assets/labs/` and the browser checks together.

The [walkthrough comments](data/annotations.yaml) are added by the [source partial](themes/proof-lab/layouts/_partials/labs/annotated.html) at build time. Each key matches the start of exactly one source line. Common comments apply to every listing for that model. Each title can override a common comment or add more. Keep explanations independent of the model and give each rejected variant a concrete counterexample. The switch hides the extra comments without removing comments in the original AnTT source.

Run `uv run --with playwright python check.py` after building. It uses Chrome to exercise the controls and test phone and desktop widths. It removes only the added comment spans from a copy of each listing and checks the remaining text against the recorded source. Screenshots go in the ignored `screenshots/` folder. To repeat the checks against the published beta, append `--live https://fable-mvp.fyi` to the command. This test requires no verification jobs.

## Guided challenges

The live and staging editors offer **Start challenge**. Steps 1 and 2 use recorded inputs. Step 3 shows what went wrong with the faulty rule and lets the visitor edit it with the supplied proof. Only a fresh verification completes the challenge. **Back to my draft** restores the original fields, including any proof hidden behind `?goal`.

In the parking editor, try `capacity + 1` and **Check with AnTT**. In the ledger, try `(sender, receiver, false)`. After a rejected proof, the [worker](../WORKER.md#protocol) can test the submitted function on ten inputs and report a mismatch. A counterexample labeled **Your rule** comes from this check. A **Recorded counterexample** describes the original exercise and remains available in the guide without the worker. The browser never executes submitted code.

Run `uv run --with playwright python check_preview.py --examples` against the local preview or add `--public` after deploying both the client and worker. This separate test submits three jobs, including a correct rule with a bad proof. Passing the ten examples leaves the rule unverified and the download unavailable.

In all builds, advance one step in the retry lab’s same-ID or fresh-ID scenario, or in either vending underpayment scenario. Choose an answer to reveal the outcome, or use the regular next action to skip the question. `check.py` covers these predictions. `check_preview.py` tests both repairs and checks that unrelated rejections get no recorded counterexample. `check_outage.py` covers the three challenge editors and all five regular editors while the checker is unavailable.

## Preview and edit

Run these commands from `workbench/site/` with Hugo Extended (tested with 0.172.4).

```sh
hugo server --disableLiveReload
hugo --minify --cleanDestinationDir --panicOnWarning
```

Edit the walkthroughs in `content/experiments/<slug>/index.md`. The custom theme in `themes/proof-lab/` builds the two experiment lists and reading order from the same pages. Use a unique ascending weight, a short question and a one-sentence description. The experiment ID selects the illustration. To start a draft, run `hugo new content experiments/example/index.md` and preview with `hugo server -D`.

Before publishing, check the seven pages at narrow and wide widths. Confirm the numerical examples against the workbench, follow the next links and check the preview image and security contact. Keep the role mailbox monitored and update the expiry in `static/.well-known/security.txt` before it lapses.

## Private browser preview

With the [dedicated staging service](../STAGING.md#dedicated-account) active, run `./preview.sh` here. It reads the SSH target from the same ignored `.env` as the deployment script, builds Hugo with `--environment staging` in a temporary directory and forwards only a private Unix socket. Open [the local experiments](http://127.0.0.1:18765/experiments/). Stop with Ctrl-C.

Each recording remains interactive on its own. The private editor beneath it calls the checker only on submission. A verified result enables a fresh recheck and ZIP download. Editing the inputs clears that result. Session tokens stay in page memory. The local relay accepts requests from its exact loopback origin and supplies the private API's expected host and origin.

Run `uv run --with playwright python check_preview.py` in another terminal for the end-to-end checks. This submits real sample jobs. It then simulates busy, expired and unavailable responses and checks the fallback at three widths. The standard build and `check.py` exclude the private editor.

Run `uv run --with-requirements ../requirements-staging.txt --with playwright python check_outage.py` for an independent failure test. It builds a temporary staging site and starts the real relay on a separate loopback port with a missing backend socket. Chrome must see 503 on each submission, keep downloads hidden and allow all five recorded examples to advance at 1280, 390 and 320 pixels. This test needs no SSH access. The ordinary preview launcher closes when the SSH tunnel exits, so test this fallback with the relay still running.

## Live beta

The [public beta installer](../deploy/live/README.md) uses a separate Hugo `live` build with five server-backed editors, a research notice and recorded examples. The ordinary `production` build is the recordings-only fallback. The private `staging` build still uses the local SSH preview. Keep the three build destinations separate.

After activation, run `uv run --with playwright python check_preview.py --public` once from this directory. It submits real examples to the public site and verifies a ZIP download, then simulates API failures locally in the test browser.

## Publish recordings

The Droplet already has a dedicated nginx site and Certbot certificate for the apex and www names. The initial bootstrap script is in `deploy/setup-nginx.sh`. Routine updates need only SSH and rsync access to the site directory.

Put the following settings in the ignored local `.env` file, replacing the example SSH destination with the deployment account or SSH alias.

```sh
DEPLOY_HOST=user@host
DEPLOY_PATH=/var/www/fable-mvp.fyi
DEPLOY_BASE_URL=https://fable-mvp.fyi/
```

Run `./deploy.sh` from this directory. The script builds locally and copies only `public/`. It leaves older remote files in place, so review removed pages and obsolete assets separately. Verify the [directory](https://fable-mvp.fyi/experiments/) after publishing.
