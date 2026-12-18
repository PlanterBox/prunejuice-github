"""What the Pull requests panel shows (ADR-034): one `Panel` per project page, from `gh.list_pulls`.

Every PR value is untrusted text. Core cleans every string and autoescapes it; here the values are also
shaped (clamped, matched against the grammar they must have) and a link is built by this module from the
repository's own owner/name and the PR number, never copied from gh's `url`.
"""

from __future__ import annotations

import os
import re
import time

from prunejuice import gitprobe

from . import gh

# Fixed prj words per failure state: gh's own message is never shown (ADR-026 §4, ADR-034).
TEXT = {
    "gh-missing": "The GitHub CLI (gh) is not installed, so pull requests cannot be listed here.",
    "gh-auth": "gh is not signed in to GitHub. Run `gh auth login` in a terminal.",
    "gh-timeout": "GitHub did not answer in time.",
    "not-github": "This project's origin is not a github.com repository, so there is nothing to list.",
    "gh-error": "gh could not list the pull requests.",
    "no-repo": "The project's repository was not found on this machine, so there is nothing to list.",
}
REVIEW = {
    "APPROVED": ("approved", "success"),
    "CHANGES_REQUESTED": ("changes requested", "danger"),
    "REVIEW_REQUIRED": ("review required", "warning"),
}
TITLE, BRANCH, LOGIN = 200, 120, 60
_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
_LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})(?:\[bot\])?|app/[A-Za-z0-9-]{1,40}")


def _clamp(text: str, n: int) -> str:
    one = " ".join(text.split())
    return one if len(one) <= n else one[: n - 1] + "…"


def link_out(owner: str, name: str) -> str:
    return f"https://github.com/{owner}/{name}/pulls"


def _row(p: dict, owner: str, name: str) -> dict:
    number = p["number"]
    author = p.get("author") or {}
    login = author.get("login") if isinstance(author.get("login"), str) else ""
    decision = REVIEW.get(p.get("reviewDecision") or "", ("", ""))
    prefix = f"https://github.com/{owner}/{name}/pull/"
    url = p.get("url") if isinstance(p.get("url"), str) else ""
    # gh's url is checked, not trusted: it must be this repository's own PR page, else plain text.
    href = f"{prefix}{number}" if number > 0 and url.lower() == f"{prefix}{number}".lower() else ""
    updated = p.get("updatedAt") if isinstance(p.get("updatedAt"), str) else ""
    return {
        "number": number,
        "href": href,
        "title": _clamp(p["title"], TITLE),
        "branch": _clamp(p["headRefName"], BRANCH),
        "author": login if _LOGIN.fullmatch(login) else _clamp(login, LOGIN),
        "draft": p["isDraft"],
        "review": decision[0],
        "review_css": decision[1],
        "updated": updated if _TIME.fullmatch(updated) else "",
    }


def _empty(state: str) -> dict:
    return {"state": state, "text": TEXT[state], "repo": "", "fallback": "", "rows": [], "full": False}


def build(origin: str | None, timeout: float | None = None) -> dict:
    """The panel's data for a repository whose origin URL is `origin`: state, fixed text, link-out, rows.
    `timeout`: what is left of the panel's budget for gh."""
    found = gh.parse_origin(origin)
    if found is None:
        return _empty("not-github")
    owner, name = found
    if timeout is not None and timeout < MIN_GH:
        state, rows = "gh-timeout", []  # no time left to start gh
    else:
        state, rows = gh.list_pulls(owner, name, timeout=timeout)
    return {
        "state": state,
        "text": "" if state == "ok" else TEXT[state],
        "repo": f"{owner}/{name}",
        "fallback": link_out(owner, name),
        "rows": [_row(p, owner, name) for p in rows],
        "full": len(rows) >= gh.LIMIT,
    }


MIN_GH = 0.3  # seconds: less than this is not worth starting gh for


def _origin(root: str, left) -> tuple[str | None, str]:
    """(origin URL, "") or (None, state): the project repo's own origin, read only when `root` is the root of
    a repository (ADR-031's identity rule: `--show-toplevel` is the project path, so a missing directory
    never resolves to an enclosing repository's origin). The probes share `gh.PROBE` seconds."""
    if not os.path.isdir(root):
        return None, "no-repo"
    spent = [0.0]

    def probe(*args: str):
        t = max(0.05, min(gh.PROBE - spent[0], left()))
        began = time.monotonic()
        got = gitprobe.run_result(root, *args, timeout=t)
        spent[0] += time.monotonic() - began
        return got

    top = probe("rev-parse", "--path-format=absolute", "--show-toplevel")
    if top.timed_out:
        return None, "gh-error"
    if top.rc != 0 or not top.out or os.path.realpath(top.out) != os.path.realpath(root):
        return None, "no-repo"
    got = probe("config", "--get", "remote.origin.url")
    if got.timed_out:
        return None, "gh-error"
    return (got.out if got.rc == 0 and got.out else None), ""


def page_panels(ctx, page: str, view: str) -> list:
    """The one `pulls` panel of a project page. Nothing for any other view or page, so only this tab ever
    starts gh. One deadline for the panel: the origin probes and gh together fit `gh.BUDGET`, which leaves
    room under core's 5 s for gh's cleanup."""
    from prunejuice.plugins import Panel

    if view != "pulls" or page != "project" or not ctx.project:
        return []
    start = time.monotonic()

    def left() -> float:
        return gh.BUDGET - (time.monotonic() - start)

    origin, state = _origin(ctx.root, left)
    data = _empty(state) if state else build(origin, left())
    return [Panel(slot="pulls", template="github/pulls.html", data=data, title="Pull requests")]
