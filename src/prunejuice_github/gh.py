"""The `gh` side of the plugin (ADR-034): the origin URL's owner/name, and one bounded `gh pr list`.

Nothing here raises to a caller for a gh problem: `list_pulls` returns `(state, rows)` where `state` is one of
the fixed `STATES`. gh's stderr and any exception text stay in this module (a debug line on the terminal at
most); a page never sees them.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from typing import Any

# The whole panel (origin probe, gh, cleanup) fits under the panel's own 5 s cut-off (PANEL_TIMEOUT), so
# gh-timeout is the plugin's word, not core's: BUDGET for probe + gh, at most CLEANUP more to reap gh's group.
BUDGET = 4.2
PROBE = 1.0  # at most, for the git probes together
CLEANUP = 0.5
TIMEOUT = BUDGET  # gh alone, when it is called without a deadline
LIMIT = 30
CAP = 2 * 1024 * 1024  # stdout bytes read; one more and gh is killed
ERR_CAP = 64 * 1024
FIELDS = "number,title,headRefName,isDraft,reviewDecision,updatedAt,url,author"

STATES = ("ok", "gh-missing", "gh-auth", "gh-timeout", "not-github", "gh-error")

# github.com only. The authority (scheme, user, host, port) and the path are checked separately, and every
# class is spelled out in ASCII: no `re.I`, no `\d`, no `\w`.
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_SCP = re.compile(r"(?P<user>[A-Za-z0-9._-]+)@github\.com:(?P<path>[^\s]+)")
_URL = re.compile(
    r"(?P<scheme>https?|ssh|git)://(?:(?P<user>[^/@:\s]+(?::[^/@\s]*)?)@)?"
    r"(?P<host>[^/@:\s]+)(?::(?P<port>[0-9]{1,5}))?/(?P<path>[^\s]+)"
)


def _path(path: str) -> tuple[str, str] | None:
    parts = path.removesuffix("/").split("/")
    if len(parts) != 2:
        return None
    owner, name = parts
    name = name.removesuffix(".git") if name.endswith(".git") else name
    if _OWNER.fullmatch(owner) and _NAME.fullmatch(name):
        return owner, name
    return None


def parse_origin(url: str | None) -> tuple[str, str] | None:
    """(owner, name) of a github.com origin URL (https, ssh, scp-like; `.git` suffix or not), else None:
    another host (an enterprise one too, `www.` too), no origin or garbage. A port is accepted only on ssh://.
    The URL itself is never shown."""
    if not isinstance(url, str) or len(url) > 300 or any(c.isspace() or ord(c) < 32 for c in url):
        return None
    if (m := _SCP.fullmatch(url)) is not None:
        return _path(m.group("path"))
    m = _URL.fullmatch(url)
    if m is None or m.group("host") != "github.com":
        return None
    if m.group("port") and m.group("scheme") != "ssh":
        return None
    return _path(m.group("path"))


def gh_bin() -> str:
    return os.environ.get("PRJ_GH_BIN") or "gh"


# gh variables that point it at another host or repository. The plugin lists github.com repositories only
# and names the host in `--repo`; an Enterprise user's `GH_HOST` must not redirect it (their enterprise
# tokens are for that host only).
HOST_VARS = frozenset({"GH_HOST", "GH_REPO", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"})


def _env() -> dict[str, str]:
    """Inherited (auth: GH_TOKEN, the keyring through HOME), without git discovery overrides or
    `HOST_VARS`, and with gh made non-interactive, colourless and pager-less."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in HOST_VARS}
    env.update(
        GH_PROMPT_DISABLED="1",
        GH_NO_UPDATE_NOTIFIER="1",
        GH_PAGER="cat",
        NO_COLOR="1",
        GIT_TERMINAL_PROMPT="0",
    )
    return env


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass


def _drain(stream, cap: int, box: dict, proc: subprocess.Popen) -> None:
    got = bytearray()
    try:
        while chunk := os.read(stream.fileno(), 65536):
            if len(got) <= cap:
                got += chunk[: cap + 1 - len(got)]
            if len(got) > cap and not box.get("over"):
                box["over"] = True
                if box.get("kill"):
                    _kill_group(proc)
    except OSError:
        pass
    box["data"] = bytes(got)


class Ran:
    def __init__(self, rc: int | None, out: bytes, err: str, over: bool = False):
        self.rc, self.out, self.err, self.over = rc, out, err, over


def run(args: list[str], *, timeout: float | None = None) -> Ran | str:
    """Run `gh args` bounded: no shell, cwd `/` (never a repository, so gh runs no git in one), stdin closed,
    stdout capped, its own process group killed at `timeout` and afterwards. Returns `Ran`, or one of the
    strings "gh-missing" | "gh-timeout" | "gh-error"."""
    timeout = TIMEOUT if timeout is None else timeout
    exe = shutil.which(gh_bin())
    if exe is None:
        return "gh-missing"
    try:
        proc = subprocess.Popen(
            [os.path.abspath(exe), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            cwd="/",
            env=_env(),
            start_new_session=True,
        )
    except FileNotFoundError:
        return "gh-missing"
    except OSError:
        return "gh-error"
    out_box: dict = {"kill": True}
    err_box: dict = {}
    readers = [
        threading.Thread(target=_drain, args=(proc.stdout, CAP, out_box, proc), daemon=True),
        threading.Thread(target=_drain, args=(proc.stderr, ERR_CAP, err_box, proc), daemon=True),
    ]
    for t in readers:
        t.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        proc.wait()
        return "gh-timeout"
    finally:
        _kill_group(proc)  # a descendant that outlived gh dies with its group
        end = time.monotonic() + CLEANUP
        for t in readers:
            t.join(max(0.0, end - time.monotonic()))
        for pipe in (proc.stdout, proc.stderr):
            pipe.close()
    return Ran(
        proc.returncode,
        out_box.get("data", b""),
        err_box.get("data", b"").decode("utf-8", errors="replace"),
        bool(out_box.get("over")),
    )


_AUTH_WORDS = ("gh auth login", "not logged in", "authentication", "bad credentials", "http 401")


def _auth_failure(ran: Ran) -> bool:
    """gh exits 4 when it needs authentication; older messages are matched as a second signal. gh's words are
    read here and never shown."""
    low = ran.err.lower()
    return ran.rc == 4 or any(w in low for w in _AUTH_WORDS)


def _int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _shape(data: Any) -> list[dict[str, Any]] | None:
    """The PR rows when `data` is what `gh pr list --json FIELDS` prints, else None."""
    if not isinstance(data, list) or len(data) > LIMIT:
        return None
    rows = []
    for p in data:
        ok = (
            isinstance(p, dict)
            and _int(p.get("number"))
            and isinstance(p.get("title"), str)
            and isinstance(p.get("headRefName"), str)
            and isinstance(p.get("isDraft"), bool)
            and isinstance(p.get("reviewDecision", ""), (str, type(None)))
            and isinstance(p.get("updatedAt", ""), str)
            and isinstance(p.get("url", ""), str)
            and (p.get("author") is None or isinstance(p["author"], dict))
        )
        if not ok:
            return None
        rows.append(p)
    return rows


def list_pulls(owner: str, name: str, *, timeout: float | None = None) -> tuple[str, list[dict[str, Any]]]:
    """Open PRs of owner/name: (state, rows): "ok" with the rows, or a failure state with none."""
    timeout = TIMEOUT if timeout is None else timeout  # read at call time
    got = run(
        [
            "pr", "list", "--repo", f"github.com/{owner}/{name}", "--state", "open", "--limit", str(LIMIT),
            "--json", FIELDS,
        ],
        timeout=timeout,
    )  # fmt: skip
    if isinstance(got, str):
        return got, []
    if got.rc != 0:
        return ("gh-auth" if _auth_failure(got) else "gh-error"), []
    if got.over:
        return "gh-error", []
    try:
        rows = _shape(json.loads(got.out.decode("utf-8")))
    except (ValueError, RecursionError):
        return "gh-error", []
    return ("ok", rows) if rows is not None else ("gh-error", [])
