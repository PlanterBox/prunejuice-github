#!/usr/bin/env python3
"""A `gh` emulator for the tests: it answers `gh pr list --json ...` and logs every call. Never the real gh,
never the network. Switches (environment):
  FAKE_GH_LOG=<file>      append {argv, cwd, env} per call (env: the variables the plugin sets)
  FAKE_GH_PRS=<file>      JSON the `pr list` prints (default: two ordinary PRs)
  FAKE_GH_MODE=<mode>     auth | auth-old | fail | hang | garbage | shape | big | grandchild | missing-repo
  FAKE_GH_PIDFILE=<file>  `hang` and `grandchild` write their pids here
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

args = sys.argv[1:]
KEYS = (
    "GH_PROMPT_DISABLED",
    "GH_NO_UPDATE_NOTIFIER",
    "GH_PAGER",
    "NO_COLOR",
    "GIT_TERMINAL_PROMPT",
    "GIT_DIR",
    "GH_HOST",
    "GH_REPO",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
)
if os.environ.get("FAKE_GH_LOG"):
    with open(os.environ["FAKE_GH_LOG"], "a") as f:
        f.write(
            json.dumps({"argv": args, "cwd": os.getcwd(), "env": {k: os.environ.get(k) for k in KEYS}}) + "\n"
        )

mode = os.environ.get("FAKE_GH_MODE", "")
SECRET = "SECRET-STDERR-gh: HTTP 500 /repos/o/n token ghp_abc123"

if mode == "auth":
    print("To get started with GitHub CLI, please run:  gh auth login", file=sys.stderr)
    raise SystemExit(4)
if mode == "auth-old":
    print(SECRET + " Bad credentials", file=sys.stderr)
    raise SystemExit(1)
if mode == "fail":
    print(SECRET, file=sys.stderr)
    raise SystemExit(1)
if mode in ("hang", "grandchild"):
    if mode == "grandchild":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        pid = child.pid
    else:
        pid = os.getpid()
    if os.environ.get("FAKE_GH_PIDFILE"):
        with open(os.environ["FAKE_GH_PIDFILE"], "w") as f:
            f.write(str(pid))
    time.sleep(60)
if mode == "garbage":
    print("this is not json " + SECRET)
    raise SystemExit(0)
if mode == "shape":
    print(json.dumps({"not": "a list"}))
    raise SystemExit(0)
if mode == "big":
    sys.stdout.write("[" + " " * (3 * 1024 * 1024) + "]")
    raise SystemExit(0)

DEFAULT = [
    {
        "number": 12,
        "title": "Add the thing",
        "headRefName": "web-4-thing",
        "isDraft": False,
        "reviewDecision": "APPROVED",
        "updatedAt": "2026-12-01T10:00:00Z",
        "url": "https://github.com/acme/widgets/pull/12",
        "author": {"login": "octocat", "name": "Octo Cat", "is_bot": False},
    },
    {
        "number": 7,
        "title": "WIP: fix",
        "headRefName": "fix-it",
        "isDraft": True,
        "reviewDecision": "",
        "updatedAt": "2026-12-17T10:00:00Z",
        "url": "https://github.com/acme/widgets/pull/7",
        "author": {"login": "dependabot[bot]"},
    },
]
path = os.environ.get("FAKE_GH_PRS")
print(json.dumps(json.loads(open(path).read()) if path else DEFAULT))
