# Fable MVP

[The public site](https://fable-mvp.fyi/) is a static Hugo project. It presents the [workbench](../README.md) as written examples. It makes no calls to the Python API, AnTT, Ollama or RunPod.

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
