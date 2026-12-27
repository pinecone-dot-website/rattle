"""Trusted Linux launcher. Run inside a transient systemd user scope, before reading stdin."""

import os
from pathlib import Path
import resource
import sys

HERE = Path(__file__).resolve().parent
ANTT = HERE.parent / "antt"
MEMORY = 384 * 1024 * 1024
PIDS = 64
SCRATCH = 16 * 1024 * 1024


def scope():
    return ["/usr/bin/systemd-run", "--user", "--scope", "--quiet",
            "-p", "CPUQuota=50%", "-p", f"MemoryMax={MEMORY}", "-p", "MemorySwapMax=0",
            "-p", f"TasksMax={PIDS}", "-p", "RuntimeMaxSec=24s", "-p", "TimeoutStopSec=1s",
            sys.executable, "-I", "-B", str(HERE / "worker_sandbox.py")]


def check_limits(group):
    # systemd can accept properties even when the controller is unavailable.
    quota, period = map(int, (group / "cpu.max").read_text().split())
    if not (0 < 2 * quota <= period and 0 < int((group / "memory.max").read_text()) <= MEMORY
            and int((group / "memory.swap.max").read_text()) == 0
            and 0 < int((group / "pids.max").read_text()) <= PIDS):
        raise RuntimeError("Missing limits")


def command():
    # An extracted distro package can be used in a private test bundle.
    private = HERE.parent / "bubblewrap/usr/bin/bwrap"
    bwrap = private if private.is_file() else Path("/usr/bin/bwrap")
    if os.geteuid() == 0 or bwrap.stat().st_mode & 0o6000:
        raise RuntimeError("Unprivileged user namespaces required")
    args = [str(bwrap), "--unshare-all", "--unshare-user", "--disable-userns",
            "--new-session", "--die-with-parent", "--cap-drop", "ALL", "--clearenv",
            "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8",
            "--setenv", "TMPDIR", "/tmp", "--setenv", "PATH", "/usr/bin",
            "--ro-bind", "/usr/lib", "/usr/lib", "--symlink", "usr/lib", "/lib",
            "--proc", "/proc", "--remount-ro", "/proc", "--dev-bind", "/dev/null", "/dev/null",
            "--size", str(SCRATCH), "--tmpfs", "/tmp"]
    if Path("/usr/lib64").is_dir():
        args += ["--ro-bind", "/usr/lib64", "/usr/lib64", "--symlink", "usr/lib64", "/lib64"]
    python = Path(sys.executable).resolve()
    if python.parent == Path("/usr/bin"):
        args += ["--ro-bind", str(python), str(python)]
    elif python.parent.parent == HERE.parent / "python":
        args += ["--ro-bind", str(python.parent.parent), "/python"]
        python = Path("/python/bin") / python.name
    else:
        raise RuntimeError("Use distro Python or the private test runtime")
    for name in ("lib", "third_party", "target/release/antt"):
        args += ["--ro-bind", str(ANTT / name), "/lab/antt/" + name]
    for name in ("agent.py", "factory.py", "tasks.py", "retries.py", "verification.py",
                 "ledger/Lib.antt", "ledger/antt-project.json", "overflow/Lib.antt",
                 "overflow/antt-project.json", "retry/Lib.antt", "vending/Machine.antt.in"):
        args += ["--ro-bind", str(HERE / name), "/lab/workbench/" + name]
    return args + ["--remount-ro", "/", "--chdir", "/lab/workbench", str(python), "-B", "-E", "-s",
                   "/lab/workbench/verification.py"]


if __name__ == "__main__":
    membership = Path("/proc/self/cgroup").read_text().splitlines()
    path = next(line[3:] for line in membership if line.startswith("0::/"))
    check_limits(Path("/sys/fs/cgroup") / path.lstrip("/"))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (2 << 20, 2 << 20))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    argv = command()
    os.execv(argv[0], argv)
