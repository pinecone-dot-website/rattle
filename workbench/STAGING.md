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

## Recovery and sustained load

Choose a private directory containing the trusted `api.tgz`, [launcher](deploy/run-staging.sh), [drill](deploy/recovery.py), [monitor](deploy/soak.py) and [log reader](deploy/traffic.py). Use the same unprivileged Debian account and digest as above. Extract into an empty directory, separate from the installed release.

```sh
umask 077
echo "$digest  api.tgz" | sha256sum -c - &&
trial=$(mktemp -d "$PWD/trial.XXXXXXXX") &&
tar -xzf api.tgz -C "$trial" antt bubblewrap workbench deps &&
cp run-staging.sh recovery.py soak.py "$trial/"
```

### Failure drill

```sh
(cd "$trial" && PYTHONPATH="$PWD/deps" /usr/bin/python3 -B -u soak.py --recovery)
```

The drill launches its own private sockets as the operator. It interrupts AnTT, terminates the broker with two outstanding requests and terminates the API. Only descendants of the disposable launcher are eligible for signals. Check for a failed request with no verdict, a successful subsequent proof, closed sockets, expired sessions and inaccessible old drafts and exports. The drill starts the stack again and exercises all four labs and a fresh export. Confirm that the runtime directory is empty and that no trial job scopes remain. Run the [browser outage test](site/README.md#private-browser-preview) separately.

The dedicated transient service uses `Restart=no`. When a child exits, the launcher closes the stack. An operator must run the verified setup command again to start another two-hour window. Restart the local preview if its tunnel has exited. A fresh session and a real verification are required to confirm recovery.

### Traffic window

Use the local nginx access logs to choose a time. The reader reports request counts, including bots, and HTTP 5xx counts. It excludes the monitor's user agent and retains no request paths, addresses or submitted data. It reads current files matching `*access.log` and assumes chronological order and coverage of the previous 14 complete Boise days. Check rotation and the unreadable list before interpreting the counts. Missing intervals count as zero.

```sh
ionice -c3 nice -n 19 /usr/bin/python3 -I traffic.py > traffic.json
python3 traffic.py --summary traffic.json
```

If necessary, an authorized operator can run the reviewed reader as the log owner from an interactive terminal. Shell redirection keeps the output private to the operator.

```sh
sudo -u www-data ionice -c3 nice -n 19 /usr/bin/python3 -I - < traffic.py > all-traffic.json
python3 traffic.py --summary all-traffic.json
```

Pick an hour with consistently high counts. Reserve at least 17 minutes before the dedicated service expires and leave the private queue free of other tests. Run the following once.

```sh
systemctl show fable-staging.service -p ActiveEnterTimestamp -p RuntimeMaxUSec
test -w /run/fable-staging/front.sock &&
(cd "$trial" && PYTHONPATH="$PWD/deps" /usr/bin/python3 -B -u soak.py)
```

The monitor makes one loopback HTTPS request per site every five seconds during the 15-minute run. It checks the certificate and uses the actual hostname. It measures the four labs, an eight-request burst, a disconnect and a new ZIP through the dedicated private socket. A failed probe, a one-second response, two consecutive readings more than 25 ms above the site's baseline median, less than 650 MiB available, any swap-out, more than 256 pages swapped in or a new service memory event stops the run. Each excess request must return busy in under 250 ms. Investigate timeouts, abnormal verdicts and incomplete cleanup before repeating.

Afterward, repeat the log command with `--end "$end"` after the script name (or after `-` for stdin). Set `end` to the printed end timestamp with its UTC offset. Compare the sum of `requests` with `historical_15m.p90` and review `http_5xx`. For planning, count a run as peak traffic only when the complete window reaches the 90th percentile of the previous two weeks of quarter-hour counts and the relevant logs are covered. A sustained computation trial alone cannot establish that the shared host was busy.
