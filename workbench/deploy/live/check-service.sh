#!/bin/bash
# Rehearse the unit's namespace restrictions without changing the system unit.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
[[ $EUID -ne 0 && -n ${XDG_RUNTIME_DIR:-} ]]
echo '1dd8d1ad1e3bdc3fc29eb78ccfed394623640cfd969c4bf9b208c07de78b668a  api.tgz' | sha256sum -c -
tmp=$(mktemp -d "$PWD/trial.XXXXXXXX")
unit="fable-rehearse-$$.service"
cleanup() {
    systemctl --user stop "$unit" >/dev/null 2>&1 || true
    rm -r -- "$tmp"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
tar -xzf api.tgz -C "$tmp" antt bubblewrap deps workbench
cp run-staging.sh "$tmp/"
mkdir "$tmp/run"
sed "s/UID_NUMBER/$(id -u)/g" fable-live.service > "$tmp/$unit"
systemd-analyze verify "$tmp/$unit"
# Use the candidate's policy. Only the rehearsal needs access to the disposable
# release under the operator's otherwise hidden home.
props=(-p "BindReadOnlyPaths=$tmp")
while IFS= read -r setting; do
    case "${setting%%=*}" in
        Type|Restart|RestartSec|TimeoutStopSec|KillMode|UMask|NoNewPrivileges|PrivateTmp|ProtectSystem|ProtectHome|IPAddressDeny|TasksMax|CPUQuota|MemoryMax|MemorySwapMax)
            props+=(-p "$setting") ;;
        BindReadOnlyPaths)
            props[1]="$setting $tmp" ;;
    esac
done < "$tmp/$unit"
systemd-run --user --collect --unit="$unit" --working-directory=/ "${props[@]}" \
    -p "BindPaths=$tmp/run" /bin/bash "$tmp/run-staging.sh" "$tmp/run"
smoke() {
    for _ in {1..120}; do
        if [[ -S $tmp/run/front.sock && $(stat -c %a "$tmp/run/front.sock") == 660 ]]; then
            /usr/bin/python3 -I smoke.py --socket "$tmp/run/front.sock"
            return
        fi
        sleep .2
    done
    systemctl --user status --no-pager "$unit" >&2 || true
    return 1
}
smoke
old=$(systemctl --user show "$unit" -p MainPID --value)
systemctl --user kill --kill-whom=main --signal=TERM "$unit"
for _ in {1..100}; do
    new=$(systemctl --user show "$unit" -p MainPID --value)
    if [[ $new != 0 && $new != "$old" ]]; then break; fi
    sleep .2
done
[[ $new != 0 && $new != "$old" ]]
smoke
systemctl --user show "$unit" -p ActiveState -p NRestarts -p MemoryPeak
