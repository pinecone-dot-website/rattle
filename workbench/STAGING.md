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
