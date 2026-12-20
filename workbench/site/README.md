# Fable MVP

[The public site](https://fable-mvp.fyi/) is a static Hugo project. Visitors replay recorded [workbench](../README.md) results in their browsers. Reading the walkthroughs and opening the proof source works without JavaScript. No API, checker or inference service runs on the public server.

## Record and test

The checked-in `data/recordings.json` lets Hugo build offline. Regenerate it after changing a model or scenario with `python3 ../record.py` from this directory. Use the [workbench setup](../README.md#run-locally) to build AnTT first. Deployments regenerate the file locally before building Hugo. A failed check stops publication.

- Retry histories come from AnTT and must agree with the independent Python replay. The deliberately faulty banks are Python controls.
- The ledger and parking examples evaluate both implementations with AnTT. Only the reference implementation has an accepted proof. The faulty functions are evaluated separately from the rejected theorem.
- Each vending step comes from evaluating the recorded sequence from the initial state. The recorder checks both underpayment policies and requires three faulty variants to fail.

The model revision identifies the last commit touching the workbench models or AnTT sources. It does not attest to a particular checker binary. Each experiment embeds its own data and loads a fingerprinted script. To add a scenario, update the recorder, the corresponding partial in `themes/proof-lab/layouts/_partials/labs/`, its script in `themes/proof-lab/assets/labs/` and the browser checks together.

Run `uv run --with playwright python check.py` after building. It uses Chrome to exercise the controls, compare the rendered source with the recordings and test phone and desktop widths. Screenshots go in the ignored `screenshots/` folder. To repeat the checks against the published site, append `https://fable-mvp.fyi` to the command.

## Preview and edit

Run these commands from `workbench/site/` with Hugo Extended (tested with 0.172.4).

```sh
hugo server --disableLiveReload
hugo --minify --cleanDestinationDir --panicOnWarning
```

Edit the walkthroughs in `content/experiments/<slug>/index.md`. The custom theme in `themes/proof-lab/` builds the two experiment lists and reading order from the same pages. Use a unique ascending weight, a short question and a one-sentence description. The experiment ID selects the illustration. To start a draft, run `hugo new content experiments/example/index.md` and preview with `hugo server -D`.

Before publishing, check the seven pages at narrow and wide widths. Confirm the numerical examples against the workbench, follow the next links and check the preview image and security contact. Keep the role mailbox monitored and update the expiry in `static/.well-known/security.txt` before it lapses.

## Publish

The Droplet already has a dedicated nginx site and Certbot certificate for the apex and www names. The initial bootstrap script is in `deploy/setup-nginx.sh`. Routine updates need only SSH and rsync access to the site directory.

Put the following settings in the ignored local `.env` file, replacing the example SSH destination with the deployment account or SSH alias.

```sh
DEPLOY_HOST=user@host
DEPLOY_PATH=/var/www/fable-mvp.fyi
DEPLOY_BASE_URL=https://fable-mvp.fyi/
```

Run `./deploy.sh` from this directory. The script builds locally and copies only `public/`. It leaves older remote files in place, so review removed pages and obsolete assets separately. Verify the [directory](https://fable-mvp.fyi/experiments/) after publishing.
