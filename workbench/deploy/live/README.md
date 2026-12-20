# Fable live beta

This deployment exposes the four experimental checkers at the existing HTTPS origin. The website and the API can fail independently. A missing worker leaves each recorded demonstration available. No AI provider is connected. Treat the checker as a [research tool](../../../README.md#security-considerations) and use fictional inputs.

## Prepare

Run `bash workbench/deploy/live/package.sh` from the repository. It regenerates the recordings and packages a separate Hugo `live` build, the systemd unit, nginx routes and installer. Keep the printed digest. The original [site deploy script](../../site/deploy.sh) publishes only the recordings root. It does not change the live beta or turn off an API.

Upload `activate.sh` and `live.tgz` from the printed directory together with the tested Debian release `api.tgz` into an operator-owned mode-0700 directory. The installer pins both the checker release and the original Certbot virtual host. Review changes to either before updating those digests. The launcher and worker bundle are the same as [dedicated staging](../../STAGING.md#dedicated-account).

To rehearse the proxy with staging running, copy `check-edge.sh`, `limits.conf`, `routes.conf` and `smoke.py` to a private directory on the host. Run `bash check-edge.sh` as the SSH operator. It starts an isolated nginx instance without a TCP listener. From the Mac's `workbench/site` directory, test a disconnected API with `uv run --with-requirements ../requirements-staging.txt --with playwright python check_outage.py --environment live`.

Before changing the service policy, run `bash check-service.sh` as the operator from a private upload directory containing `api.tgz`, `run-staging.sh`, `fable-live.service` and `smoke.py`. This checks a real proof and rechecked export before and after a supervised restart. The worker needs access to the service account's systemd socket to create a bounded scope. [Debian's systemd documentation](https://manpages.debian.org/trixie/systemd/systemd.exec.5.en.html) explains why `ProtectHome=yes` also hides `/run/user`. Use `ProtectHome=tmpfs` and bind back only the service account's runtime directory read-only. The rehearsal also binds its temporary release directory so it can run under the SSH account. The production unit reads the release under `/opt`.

## Activate

From an interactive SSH terminal in the upload directory, run `bash activate.sh "$digest"` with the trusted SHA-256 of `live.tgz`. The script verifies the packages twice, including on root-owned copies. It provisions a separate locked account and checks automatic recovery before reloading nginx. The previous virtual host and static tree remain available. A failed startup, restart, nginx validation, reload or post-switch smoke test triggers rollback. Installing the account and release leaves them on disk even after rollback.

- The service uses a private Unix socket. Only nginx serves public traffic. It accepts same-origin POSTs to session, check and export. Draft lookup stays private. Request bodies are capped at 4 KiB. The proxy forwards only selected headers and omits API access logs.
- The edge allows 18 requests per minute per client IP with a burst of eight, four sessions per minute with a burst of four, two simultaneous connections per IP and twelve total. The broker still allows one active and one waiting job. The API's shared quota of 60 requests per minute also applies.
- The API stack has 192 MiB and 25% of one CPU. Checker scopes share a 512 MiB, half-CPU user slice. Each job is bounded to 384 MiB and 64 tasks. The system service restarts after three seconds, with at most four starts in two minutes. It starts at boot and has no two-hour expiry.
- The live web root is `/var/www/fable-mvp-live`. The previous site remains at `/var/www/fable-mvp.fyi`. The root-owned checker release and rollback tools are under `/opt/fable-live`.

## Observe and roll back

On the Droplet, check the service and exercise a real proof and fresh download through loopback HTTPS. The smoke check uses the public hostname and validates the certificate.

```sh
systemctl show fable-live -p ActiveState -p NRestarts -p MemoryCurrent
sudo journalctl -u fable-live -n 30 --no-pager
python3 -I /opt/fable-live/smoke.py --edge
free -m
```

If other sites degrade, the worker is unstable or the public experiment should end, run `sudo /opt/fable-live/rollback.sh`. It checks for intervening nginx changes, restores the previous Fable virtual host, validates and reloads nginx, then stops and disables the worker. If the virtual host has drifted, it disables the worker and asks for a manual comparison. Confirm the recorded labs load and `/api/session` no longer accepts submissions. After a normal rollback the verified installer can be run again.

Complete a [measured peak trial](../../STAGING.md#traffic-window) before increasing capacity. The existing load generator targets private staging. Avoid running two checker pools concurrently on this small host.
