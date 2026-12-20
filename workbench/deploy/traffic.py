"""Aggregate nginx timestamps and statuses locally, without emitting visitor records."""

import argparse
import json
import math
import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

STAMP = re.compile(rb'\[(\d\d/\w\w\w/\d{4}:\d\d:\d\d):(\d\d) ([+-]\d{4})\] ".*?" (\d{3}) ')
LOCAL = ZoneInfo("America/Boise")
QUARTER = timedelta(minutes=15)
BLOCK = 512 * 1024


def backwards(stream):
    """Read a log from the end, keeping lines across block boundaries."""
    stream.seek(0, 2)
    cursor, suffix = stream.tell(), b""
    while cursor:
        size = min(BLOCK, cursor)
        cursor -= size
        stream.seek(cursor)
        lines = (stream.read(size) + suffix).split(b"\n")
        suffix = lines.pop(0) if cursor else b""
        yield from reversed(lines)


def aggregate(root, end):
    today = end.astimezone(LOCAL).date()
    first = today - timedelta(days=14)
    start = end - QUARTER
    counts, errors, quarters, recent, failures = (Counter() for _ in range(5))
    skipped, included = [], []
    for path in sorted(root.glob("*access.log")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            stream = path.open("rb")
        except PermissionError:
            skipped.append(path.name)
            continue
        included.append(path.name)
        last = None
        with stream:
            for line in backwards(stream):
                if b"Fable-origin-trial/" in line or b"Fable-recovery/" in line:
                    continue
                match = STAMP.search(line)
                if not match:
                    continue
                stamp = match[1], match[3]
                if stamp != last:
                    minute = datetime.strptime(b" ".join(stamp).decode(), "%d/%b/%Y:%H:%M %z")
                    local = minute.astimezone(LOCAL)
                    if local.date() < first:
                        break
                    hour = local.strftime("%Y-%m-%d %H")
                    quarter = int(minute.timestamp()) // 900
                    near_window = minute <= end and minute + timedelta(minutes=1) > start
                    last = stamp
                failed = match[4].startswith(b"5")
                if near_window and start <= minute.replace(second=int(match[2])) < end:
                    recent[path.name] += 1
                    failures[path.name] += failed
                if local.date() < today:
                    counts[hour] += 1
                    errors[hour] += failed
                    quarters[quarter] += 1

    # Include quiet intervals when ranking traffic. Use elapsed time across DST changes.
    low, high = (
        int(datetime.combine(day, datetime.min.time(), LOCAL).timestamp()) // 900
        for day in (first, today)
    )
    values = sorted(quarters[i] for i in range(low, high))
    return {
        "included": included,
        "unreadable": skipped,
        "timezone": LOCAL.key,
        "from": first.isoformat(),
        "until_exclusive": today.isoformat(),
        "window_start": start.isoformat(),
        "window_end_exclusive": end.isoformat(),
        "requests": dict(recent),
        "http_5xx": dict(failures),
        "historical_15m": {
            "intervals": len(values),
            "median": median(values),
            "p90": values[math.ceil(0.90 * len(values)) - 1],
            "p95": values[math.ceil(0.95 * len(values)) - 1],
            "max": max(values),
        },
        "hours": {k: [v, errors[k]] for k, v in sorted(counts.items())},
    }


def hourly(report):
    first = date.fromisoformat(report["from"])
    days = (date.fromisoformat(report["until_exclusive"]) - first).days
    for hour in range(24):
        values = [
            report["hours"].get(f"{first + timedelta(days=i)} {hour:02d}", [0, 0])[0]
            for i in range(days)
        ]
        yield hour, median(values), sum(values), max(values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--summary", type=Path, help="Read a previously generated aggregate")
    mode.add_argument("--end", type=datetime.fromisoformat, help="Exclusive ISO timestamp with offset")
    args = parser.parse_args()
    if not args.summary:
        now = datetime.now(UTC)
        end = args.end or now.replace(second=0, microsecond=0)
        if end.tzinfo is None or end > now:
            parser.error("Use a past time with an explicit UTC offset")
        print(json.dumps(aggregate(Path("/var/log/nginx"), end.astimezone(UTC))))
    else:
        report = json.loads(args.summary.read_text())
        print({k: v for k, v in report.items() if k != "hours"})
        print("hour median total max")
        for row in hourly(report):
            print(*row)
        print("Busiest hours", sorted(report["hours"].items(), key=lambda x: x[1][0], reverse=True)[:5])
