"""The bounded `gh` runner and the failure states (ADR-034). The real gh is never run."""

from __future__ import annotations

import json
import os
import time

import pytest

from prunejuice_github import gh, view


def test_the_command_cwd_and_environment(fake_gh):
    state, rows = gh.list_pulls("acme", "widgets")
    assert state == "ok" and [r["number"] for r in rows] == [12, 7]
    [call] = fake_gh.calls()
    assert call["argv"] == [
        "pr", "list", "--repo", "github.com/acme/widgets", "--state", "open", "--limit", "30",
        "--json", "number,title,headRefName,isDraft,reviewDecision,updatedAt,url,author",
    ]  # fmt: skip
    assert call["cwd"] == "/"  # never a repository
    assert call["env"] == {
        "GH_PROMPT_DISABLED": "1",
        "GH_NO_UPDATE_NOTIFIER": "1",
        "GH_PAGER": "cat",
        "NO_COLOR": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_DIR": None,
        "GH_HOST": None,
        "GH_REPO": None,
        "GH_ENTERPRISE_TOKEN": None,
        "GITHUB_ENTERPRISE_TOKEN": None,
    }


def test_git_discovery_overrides_are_not_passed_on(fake_gh, monkeypatch):
    monkeypatch.setenv("GIT_DIR", "/somewhere/else")
    gh.list_pulls("acme", "widgets")
    assert fake_gh.calls()[0]["env"]["GIT_DIR"] is None


def test_an_inherited_enterprise_host_cannot_redirect_the_call(fake_gh, monkeypatch):
    for k, v in (
        ("GH_HOST", "ghe.corp.example"),
        ("GH_REPO", "ghe.corp.example/x/y"),
        ("GH_ENTERPRISE_TOKEN", "t1"),
        ("GITHUB_ENTERPRISE_TOKEN", "t2"),
        ("GH_TOKEN", "kept"),
    ):
        monkeypatch.setenv(k, v)
    gh.list_pulls("acme", "widgets")
    [call] = fake_gh.calls()
    assert call["argv"][call["argv"].index("--repo") + 1] == "github.com/acme/widgets"
    assert call["env"]["GH_HOST"] is None and call["env"]["GH_REPO"] is None
    assert call["env"]["GH_ENTERPRISE_TOKEN"] is None and call["env"]["GITHUB_ENTERPRISE_TOKEN"] is None
    assert "GH_TOKEN" in gh._env()  # the github.com token is inherited


def test_gh_missing(monkeypatch):
    monkeypatch.setenv("PRJ_GH_BIN", "/nonexistent/gh-not-here")
    assert gh.list_pulls("acme", "widgets") == ("gh-missing", [])


@pytest.mark.parametrize(
    ("mode", "state"),
    [
        ("auth", "gh-auth"),
        ("auth-old", "gh-auth"),
        ("fail", "gh-error"),
        ("garbage", "gh-error"),
        ("shape", "gh-error"),
        ("big", "gh-error"),
    ],
)
def test_failure_states(fake_gh, mode, state):
    fake_gh.mode(mode)
    assert gh.list_pulls("acme", "widgets") == (state, [])


def test_timeout_kills_gh(fake_gh, tmp_path, monkeypatch):
    pidfile = tmp_path / "pid"
    monkeypatch.setenv("FAKE_GH_PIDFILE", str(pidfile))
    fake_gh.mode("hang")
    t = time.monotonic()
    assert gh.list_pulls("acme", "widgets", timeout=0.6) == ("gh-timeout", [])
    assert time.monotonic() - t < 3
    assert not _alive(int(pidfile.read_text()))


def test_timeout_kills_the_whole_process_group(fake_gh, tmp_path, monkeypatch):
    pidfile = tmp_path / "pid"
    monkeypatch.setenv("FAKE_GH_PIDFILE", str(pidfile))
    fake_gh.mode("grandchild")
    assert gh.list_pulls("acme", "widgets", timeout=0.8) == ("gh-timeout", [])
    time.sleep(0.2)
    assert not _alive(int(pidfile.read_text()))  # gh's child died with it


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # a zombie that nobody reaped is not running
        return "Z" not in os.popen(f"ps -o stat= -p {pid}").read()
    except OSError:
        return True


def test_the_budget_and_cleanup_fit_under_the_panel_timeout():
    from prunejuice.web import panels

    assert gh.BUDGET + gh.CLEANUP < panels.PANEL_TIMEOUT
    assert gh.PROBE < gh.BUDGET


def test_the_timeout_is_read_at_call_time(fake_gh, monkeypatch):
    monkeypatch.setattr(gh, "TIMEOUT", 0.5)
    fake_gh.mode("hang")
    t = time.monotonic()
    assert gh.list_pulls("acme", "widgets") == ("gh-timeout", [])
    assert time.monotonic() - t < 2


def test_one_deadline_for_probe_gh_and_cleanup(fake_gh, monkeypatch, repo_with_origin):
    """A slow git probe takes from gh's share; the whole panel stays under core's 5 s."""
    from prunejuice.web import panels

    repo = repo_with_origin()
    real = view.gitprobe.run_result

    def slow(*a, **k):
        time.sleep(0.4)
        return real(*a, **k)

    monkeypatch.setattr(view.gitprobe, "run_result", slow)
    monkeypatch.setattr(gh, "BUDGET", 1.5)
    fake_gh.mode("hang")
    t = time.monotonic()
    [panel] = view.page_panels(_ctx(str(repo)), "project", "pulls")
    took = time.monotonic() - t
    assert panel.data["state"] == "gh-timeout"
    assert 1.4 <= took < 1.5 + gh.CLEANUP + 0.3  # two 0.4 s probes, then gh got only the rest
    assert took < panels.PANEL_TIMEOUT


def test_no_time_left_starts_no_gh(fake_gh, monkeypatch, repo_with_origin):
    repo = repo_with_origin()
    monkeypatch.setattr(gh, "BUDGET", 0.1)
    [panel] = view.page_panels(_ctx(str(repo)), "project", "pulls")
    assert panel.data["state"] == "gh-timeout" and fake_gh.calls() == []


def test_a_missing_subdirectory_of_a_repository_is_not_that_repository(fake_gh, repo_with_origin):
    outer = repo_with_origin()  # origin github.com/acme/widgets
    [panel] = view.page_panels(_ctx(str(outer / "not" / "there")), "project", "pulls")
    assert panel.data["state"] == "no-repo" and panel.data["fallback"] == ""
    sub = outer / "sub"
    sub.mkdir()  # exists, but is a directory inside the repository, not its root
    [panel] = view.page_panels(_ctx(str(sub)), "project", "pulls")
    assert panel.data["state"] == "no-repo"
    assert fake_gh.calls() == []
    [panel] = view.page_panels(_ctx(str(outer)), "project", "pulls")
    assert panel.data["state"] == "ok"


def test_stderr_and_exceptions_never_reach_the_data(fake_gh, monkeypatch):
    fake_gh.mode("fail")
    monkeypatch.setattr(view, "_origin", lambda root, left: ("https://github.com/acme/widgets.git", ""))
    [panel] = view.page_panels(_ctx("/x"), "project", "pulls")
    assert panel.data["state"] == "gh-error"
    assert "SECRET" not in json.dumps(dict(panel.data)) and "ghp_" not in json.dumps(dict(panel.data))


def _ctx(root):
    from types import SimpleNamespace

    return SimpleNamespace(project="pa", root=root)


def test_only_the_pulls_view_of_a_project_starts_gh(fake_gh, monkeypatch):
    monkeypatch.setattr(view, "_origin", lambda root, left: ("https://github.com/acme/widgets.git", ""))
    for v in ("overview", "context", "journal"):
        assert view.page_panels(_ctx("/x"), "project", v) == []
    assert view.page_panels(_ctx("/x"), "team", "pulls") == []
    assert fake_gh.calls() == []


def test_hostile_rows_are_shaped(monkeypatch):
    prs = [
        {
            "number": 5,
            "title": '<img src=x onerror=alert(1)> hx-get="/x" ' + "t" * 500,
            "headRefName": "b\x1b[31mad\nbranch",
            "isDraft": False,
            "reviewDecision": "SOMETHING_NEW",
            "updatedAt": "not a time",
            "url": "https://evil.example/acme/widgets/pull/5",
            "author": {"login": "<script>x</script>‮"},
        },
        {"number": 6, "title": "ok", "headRefName": "b", "isDraft": True, "reviewDecision": None,
         "updatedAt": "2026-12-01T10:00:00Z", "url": "javascript:alert(1)", "author": None},
        {"number": 7, "title": "ok", "headRefName": "b", "isDraft": True, "reviewDecision": "",
         "updatedAt": "2026-12-01T10:00:00Z", "url": "https://github.com/ACME/Widgets/pull/7",
         "author": {"login": "dependabot[bot]"}},
    ]  # fmt: skip
    monkeypatch.setattr(gh, "list_pulls", lambda o, n, **k: ("ok", prs))
    data = view.build("git@github.com:acme/widgets.git")
    a, b, c = data["rows"]
    assert a["href"] == "" and b["href"] == ""  # a url elsewhere is dropped
    assert c["href"] == "https://github.com/acme/widgets/pull/7"  # our own, never gh's
    assert len(a["title"]) <= 200 and "\n" not in a["branch"]
    assert a["review"] == "" and a["updated"] == ""
    assert b["author"] == "" and c["author"] == "dependabot[bot]"
