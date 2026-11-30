#!/usr/bin/env python3
"""Rebuild reports/ and push it to main, with no AI (Steven, 2026-11-29).

Run once a day by Windows Task Scheduler on the PC (setup in README.md, "Reports"). It works in its
own detached worktree, so it never touches a checkout someone is working in:

  1. fetch origin and move the worktree to origin/main
  2. run tools/build_reports.py there (SUNSET_NAS from the git-ignored tools/camera_check.hosts)
  3. if reports/ changed, commit only reports/ as SWS-Chipkin and push it to main

The push uses the funvill account's gh token (ssmethurst can't push to the repository) without
switching the active gh account. Prints one line per step; a log goes to the worktree's parent.

  python tools/daily_reports.py [--dry-run]     # --dry-run builds but doesn't commit or push
"""
import argparse, datetime, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def main_checkout():
    """The main checkout (which holds the git-ignored hosts file), even when run from the worktree.
    Falls back to this file's own checkout if git can't answer, so the job can still log the error."""
    try:
        return Path(subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=HERE,
                                   capture_output=True, text=True, check=True).stdout.strip()).parent
    except (OSError, subprocess.CalledProcessError):
        return HERE


REPO = main_checkout()
WORKTREE = REPO.parent / "project-sunshine-reports"
PUSH_ACCOUNT = "funvill"
AUTHOR = ["-c", "user.name=SWS-Chipkin", "-c", "user.email=sws-dev@chipkin.com"]


def log(msg):
    line = f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%dT%H:%M:%SZ} {msg}"
    print(line, flush=True)
    with open(WORKTREE.parent / "project-sunshine-reports.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run(cmd, cwd=WORKTREE, env=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f"failed: {' '.join(cmd[:3])}: {(r.stderr or r.stdout).strip()[-300:]}")
    return r


def nas_path():
    for line in (REPO / "tools" / "camera_check.hosts").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].lower() == "nas":
            return parts[1]
    raise SystemExit("no 'nas' line in tools/camera_check.hosts")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="build, but don't commit or push")
    a = ap.parse_args()
    try:
        _main(a)
    except SystemExit as e:
        if e.code not in (None, 0):
            log(f"ERROR {e.code}")
        raise
    except BaseException as e:   # any other failure (a missing file, a full disk, a bug) is logged too
        log(f"ERROR {type(e).__name__}: {e}")
        raise


def _main(a):
    run(["git", "fetch", "-q", "origin", "main"], cwd=REPO)
    if not (WORKTREE / ".git").exists():
        run(["git", "worktree", "add", "-q", "--detach", str(WORKTREE), "origin/main"], cwd=REPO)
    run(["git", "checkout", "-q", "--detach", "origin/main"])
    run(["git", "reset", "-q", "--hard", "origin/main"])
    run(["git", "clean", "-q", "-fd", "--", "reports"])

    hosts = REPO / "tools" / "camera_check.hosts"   # git-ignored; build_reports.py reads it too
    (WORKTREE / "tools" / "camera_check.hosts").write_bytes(hosts.read_bytes())
    env = dict(os.environ, SUNSET_NAS=nas_path())
    r = run([sys.executable, "tools/build_reports.py"], env=env)
    log("built: " + (r.stdout.strip().splitlines() or ["?"])[-1].split(" (")[-1].rstrip(")"))

    run(["git", "add", "-A", "--", "reports"])
    if not run(["git", "diff", "--cached", "--quiet"], check=False).returncode:
        log("no change")
        return
    if a.dry_run:
        log("dry run: changes left uncommitted in " + str(WORKTREE))
        return
    day = datetime.date.today().isoformat()
    run(["git", *AUTHOR, "commit", "-q", "-m", f"Daily report, {day}\n\nRebuilt reports/ with "
         "tools/build_reports.py, run by tools/daily_reports.py\n(Task Scheduler on the PC).\n\n"
         ""])
    token = run(["gh", "auth", "token", "-u", PUSH_ACCOUNT]).stdout.strip()
    run(["git", "push", "-q", "origin", "HEAD:main"], env=dict(os.environ, GH_TOKEN=token))
    log("pushed " + run(["git", "rev-parse", "--short", "HEAD"]).stdout.strip())


if __name__ == "__main__":
    main()
