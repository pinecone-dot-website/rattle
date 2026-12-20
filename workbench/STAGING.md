# Private verification API

The [API](staging.py) uses a standalone [nginx configuration](staging-nginx.conf), aiohttp and the [isolated worker](WORKER.md). The three processes communicate over Unix sockets in a directory accessible only to their owner. There is no TCP listener. Production nginx, the Hugo site and the local development server are independent. Access to the private directory grants the ability to create sessions.

## Repeat the trial

Use an unprivileged Linux account, the worker prerequisites, nginx at `/usr/sbin/nginx` and the matching release checker. Install [the API dependency](requirements-staging.txt) into a private directory for the distro Python interpreter. Run from the repository root. Use a fresh dependency directory each time.

```sh
umask 077
deps=$(mktemp -d)
uv pip install --python /usr/bin/python3 --target "$deps" -r workbench/requirements-staging.txt
export PYTHONPATH="$deps"
/usr/bin/python3 -m unittest discover -s workbench
/usr/bin/python3 workbench/check_staging.py
```

The [trial](check_staging.py) starts the broker, API and a separate nginx process in a temporary systemd slice. It tests Host and Origin, replays the four labs with streamed responses, disconnects a client, bursts eight requests, checks session separation and downloads a freshly rechecked example. It stops all three processes and checks for leftover tasks. The test account needs a working systemd user manager. The Droplet trials also used an independent site monitor. Run that comparison again before enabling any live public path.

For manual testing, start these processes in separate terminals under the same account with the dependency directory on PYTHONPATH. Define `repo` as the absolute checkout root and `run` as the same new mode-0700 directory in each terminal. Run the last command from that runtime directory so the private sockets resolve there.

```sh
/usr/bin/python3 "$repo/workbench/worker.py" serve "$run/worker.sock"
/usr/bin/python3 "$repo/workbench/staging.py" "$run"
(cd "$run" && /usr/sbin/nginx -p "$run/" -e stderr -c "$repo/workbench/staging-nginx.conf")
```

Stop in reverse order with Ctrl-C. Use a new runtime directory after a crash. The standalone configuration must stay separate from the public nginx configuration.

## Protocol

All calls are POST with a single JSON object up to 4 KiB and a Content-Length. Use Host `fable-mvp.fyi` and Origin `https://fable-mvp.fyi`. The URL below supplies the Host header. The Unix socket carries the request locally.

```sh
curl --unix-socket "$run/front.sock" -H 'Origin: https://fable-mvp.fyi' \
  --json '{}' http://fable-mvp.fyi/api/session
```

Use the returned token in `Authorization: Bearer <token>` on subsequent requests. Keep tokens in memory and out of URLs and logs.

| Route          | Body                                   | Result                                                                       |
| -------------- | -------------------------------------- | ---------------------------------------------------------------------------- |
| `/api/session` | `{}` without credentials               | New random token and idle lifetime                                           |
| `/api/check`   | A [worker request](WORKER.md#protocol) | Verdict, timings and a session-scoped ID for verified, rejected or open work |
| `/api/draft`   | `{"id":"…"}`                           | Exact saved request and last verdict                                         |
| `/api/export`  | `{"id":"…"}`                           | ZIP only after a fresh verification of that saved request                    |

For progress set `Accept: application/x-ndjson` on checks. Read the submitted line, pending heartbeats every two seconds, then a final result. Only the terminal verified result represents success. A stream can end with busy or failed even after HTTP 200. Closing the connection cancels pending work. JSON clients receive 503 for a busy or unavailable worker and 504 for a timeout.

Sessions expire after 15 idle minutes. The API retains the last eight completed proof attempts per session in memory, up to 64 sessions. Restarting clears them. Missing or foreign IDs return 404, expired credentials 401 and an unverified export 409. The API limits a session to 24 requests per rolling minute and the shared private peer to 60. nginx also limits arrivals to two per second with a burst of 24. Limits return 429. The Unix socket treats all clients as one peer. A future public proxy must rate-limit the actual client IP before forwarding requests.

The archive contains a relative-path project, the submitted inputs and instructions for checking the model in a pinned checkout. For retry and vending the proof covers the model. The recorded inputs identify the replay. Only run matching, trusted versions of the worker and API together. The [research limitations](../README.md#security-considerations) still apply.

## Before persistent staging

Provision a dedicated unprivileged account with a systemd user manager and the required cgroup controllers. Keep the release tree immutable to the service. Repeat the trial under representative traffic, check browser downloads and fallback behavior before considering a public route. No account creation, privileged service installation or public routing is performed by the trial.

## Dedicated account

The [setup script](deploy/setup-staging.sh) needs an interactive sudo terminal on the Debian 13 host. Run it as the SSH operator, whose primary group must be private. It creates the locked, non-login `fable-staging` account, enables its systemd user manager with linger and installs a root-owned copy of a tested release under `/opt/fable-staging`. It starts a two-hour transient service. The account, user manager and release persist when the service stops. It does not edit the system nginx configuration or listen on a TCP port.

Use the tested Linux release bundle with the distro Python 3.13 wheels in `deps/`, extracted Bubblewrap in `bubblewrap/`, the checker, standard library and symlink targets in `antt/`, and matching worker and API files in `workbench/`. Include `staging-nginx.conf`. Copy the bundle as `api.tgz` alongside both scripts in a private directory. Compare the digest with the trusted local build. The installer verifies the digest again on the root-owned copy before extraction. Never install an untrusted archive.

From the upload directory in a terminal on the Droplet, run the following with the verified digest.

```sh
bash setup-staging.sh "$digest"
systemctl is-active fable-staging.service
test -w /run/fable-staging/front.sock
```

The [launcher](deploy/run-staging.sh) exposes only the private nginx socket to the operator's group. Its worker and API sockets remain in a mode-0700 subdirectory. The 192 MiB limit on the launcher unit covers the broker, API and nginx. Sandboxed jobs have their own 384 MiB user scopes. To stop early use `sudo systemctl stop fable-staging.service`. Inspect startup errors with `sudo journalctl -u fable-staging.service -n 30`. Check that the front socket disappears on shutdown.

On the Mac, run [the browser preview](site/README.md#private-browser-preview). The default socket is `/run/fable-staging/front.sock`. For an isolated trial, the launcher also accepts a private absolute path ending in `/front.sock` as its only argument. Stop the temporary preview before switching accounts. Verify a real job through the dedicated account before treating provisioning as complete. A successful session handshake alone does not exercise the sandbox.
