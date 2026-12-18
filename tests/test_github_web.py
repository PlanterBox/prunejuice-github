"""The Pull requests tab and its lazy panel through `prj web` (ADR-034, ADR-032, ADR-028)."""

from __future__ import annotations

import re

import pytest

from prunejuice.testing.plugins import FakeEP, catalog_text, install, plugin

FRAGMENT = "/projects/pa/pulls/panels/github/"
PAGE = "/projects/pa/pulls/"


@pytest.fixture
def env(tmp_path, monkeypatch, fake_gh, repo_with_origin):
    """Team alpha lists github (project pa, a repo with a github origin); team bravo lists nothing (pb)."""
    repo_with_origin()
    repo_with_origin("https://github.com/acme/other.git", name="pb")
    cat = tmp_path / "catalog.toml"
    cat.write_text(catalog_text(str(tmp_path / "homes"), str(tmp_path / "repos"), a_plugins='["github"]'))
    monkeypatch.setenv("PRJ_CATALOG", str(cat))
    return fake_gh


def get(url, **headers):
    from prunejuice.web.prj_web_console import make_app

    make_app()
    from django.test import Client

    r = Client().get(url, HTTP_HOST="127.0.0.1", **headers)
    return r.status_code, r.content.decode(), r


def hrefs(body: str) -> list[str]:
    """The href of every real <a> element (text that merely looks like one is escaped and not counted)."""
    from html.parser import HTMLParser

    found: list[str] = []

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                found.extend(v for k, v in attrs if k == "href")

    P().feed(body)
    return found


def partial(url=FRAGMENT):
    return get(url, HTTP_HX_REQUEST="true")


def test_the_plugin_is_loaded_and_fills_pulls_only():
    from prunejuice import plugins

    row = plugins.manager().rows["github"]
    assert row.status == "loaded" and not row.problems
    assert row.views == frozenset({"pulls"})


def test_tab_is_offered_when_the_team_lists_github(env):
    status, body, _ = get("/projects/pa/")
    assert status == 200 and 'href="/projects/pa/pulls/"' in body and ">Pull requests<" in body
    # the page itself holds a lazy region and runs no gh
    status, body, _ = get(PAGE)
    assert status == 200
    assert f'hx-get="{FRAGMENT}"' in body and 'hx-trigger="load"' in body
    assert env.calls() == []


def test_tab_is_hidden_and_404_for_a_team_that_does_not_list_github(env):
    status, body, _ = get("/projects/pb/")
    assert status == 200 and "/projects/pb/pulls/" not in body
    assert get("/projects/pb/pulls/")[0] == 404
    assert get("/projects/pb/pulls/panels/github/")[0] == 404
    assert get("/projects/pb/pulls/panels/github/", HTTP_HX_REQUEST="true")[0] == 404
    assert env.calls() == []  # a team that does not list github never spawns gh


def test_no_other_page_spawns_gh(env):
    for url in ("/", "/projects/pa/", "/projects/pa/context/", "/projects/pa/worktrees/", "/teams/alpha/",
                "/teams/alpha/context/", "/plugins/", "/projects/pb/", PAGE):  # fmt: skip
        assert get(url)[0] == 200, url
    assert env.calls() == []


def test_team_without_the_plugin_loaded_has_no_tab(tmp_path, monkeypatch, fake_gh, repo_with_origin):
    repo_with_origin()
    cat = tmp_path / "catalog.toml"
    cat.write_text(catalog_text(str(tmp_path / "homes"), str(tmp_path / "repos"), a_plugins="[]"))
    monkeypatch.setenv("PRJ_CATALOG", str(cat))
    assert "/projects/pa/pulls/" not in get("/projects/pa/")[1]
    assert get(FRAGMENT)[0] == 404 and fake_gh.calls() == []


def test_the_table(env):
    status, body, r = partial()
    assert status == 200
    assert "<html" not in body and "<table" in body
    assert 'href="https://github.com/acme/widgets/pull/12"' in body and "#12" in body
    assert "Add the thing" in body and "web-4-thing" in body and "octocat" in body
    assert "approved" in body and "draft" in body and "dependabot[bot]" in body
    assert 'href="https://github.com/acme/widgets/pulls"' in body  # the link-out is always there
    assert "<time" in body and "ago" in body or "2026-12-01" in body
    assert r["Vary"] and "HX-Request" in r["Vary"]
    [call] = env.calls()
    assert call["argv"][:4] == ["pr", "list", "--repo", "github.com/acme/widgets"]


def test_the_empty_list(env):
    env.prs([])
    status, body, _ = partial()
    assert status == 200 and "No open pull requests in" in body and "<table" not in body
    assert "https://github.com/acme/widgets/pulls" in body


@pytest.mark.parametrize(
    ("mode", "text"),
    [
        ("auth", "gh is not signed in to GitHub"),
        ("auth-old", "gh is not signed in to GitHub"),
        ("fail", "gh could not list the pull requests"),
        ("garbage", "gh could not list the pull requests"),
    ],
)
def test_failure_states_show_fixed_text_and_the_link_out(env, mode, text):
    env.mode(mode)
    status, body, _ = partial()
    assert status == 200
    assert text in body
    assert 'href="https://github.com/acme/widgets/pulls"' in body
    for leak in ("SECRET", "ghp_", "HTTP 500", "token", "Traceback", "Bad credentials", "/repos/o/n"):
        assert leak not in body


def test_gh_missing(env, monkeypatch):
    monkeypatch.setenv("PRJ_GH_BIN", "/nonexistent/gh-not-here")
    status, body, _ = partial()
    assert status == 200 and "The GitHub CLI (gh) is not installed" in body
    assert 'href="https://github.com/acme/widgets/pulls"' in body


def test_timeout_is_a_fixed_text(env, monkeypatch):
    from prunejuice_github import gh

    monkeypatch.setattr(gh, "BUDGET", 1.0)
    env.mode("hang")
    status, body, _ = partial()
    assert status == 200 and "GitHub did not answer in time" in body
    assert 'href="https://github.com/acme/widgets/pulls"' in body


@pytest.mark.parametrize(
    "origin", ["https://gitlab.com/acme/widgets.git", "https://github.example.com/a/b.git", "not a url", ""]
)
def test_not_github(tmp_path, monkeypatch, fake_gh, repo_with_origin, origin):
    repo_with_origin(origin)
    cat = tmp_path / "catalog.toml"
    cat.write_text(catalog_text(str(tmp_path / "homes"), str(tmp_path / "repos"), a_plugins='["github"]'))
    monkeypatch.setenv("PRJ_CATALOG", str(cat))
    status, body, _ = partial()
    assert status == 200 and "not a github.com repository" in body
    assert "github.com/" not in body.replace("https://github.com/acme/other", "")  # no link-out to guess at
    assert fake_gh.calls() == []  # and gh never ran


def test_the_repo_that_does_not_exist_on_disk(tmp_path, monkeypatch, fake_gh):
    cat = tmp_path / "catalog.toml"
    cat.write_text(catalog_text(str(tmp_path / "homes"), str(tmp_path / "gone"), a_plugins='["github"]'))
    monkeypatch.setenv("PRJ_CATALOG", str(cat))
    status, body, _ = partial()
    assert status == 200 and "repository was not found" in body and fake_gh.calls() == []


def test_hostile_pr_data_renders_safely(env):
    env.prs(
        [
            {
                "number": 99,
                "title": '<script>alert(1)</script><b hx-get="/x" onclick="x()">bold</b> [a](javascript:alert(1))',
                "headRefName": '"><img src=x onerror=alert(2)>',
                "isDraft": True,
                "reviewDecision": "APPROVED",
                "updatedAt": "2026-12-01T10:00:00Z",
                "url": "https://evil.example/acme/widgets/pull/99",
                "author": {"login": '<a href="javascript:alert(3)">x</a>'},
            },
            {
                "number": 100,
                "title": "second",
                "headRefName": "b",
                "isDraft": False,
                "reviewDecision": "",
                "updatedAt": "2026-12-01T10:00:00Z",
                "url": "javascript:alert(4)",
                "author": {"login": "ok-user"},
            },
        ]
    )
    status, body, _ = partial()
    assert status == 200
    for raw in ("<script", "<img", "<b ", "evil.example"):
        assert raw not in body, raw
    # what is left of the hostile text is escaped text, never an element with such an attribute
    assert not re.search(
        r"<[a-z][^>]*(hx-|onclick|onerror|javascript:)", body.replace("<div hx-disable>", "")
    )
    assert "&lt;script&gt;" in body
    links = hrefs(body)
    assert links == ["https://github.com/acme/widgets/pulls"]  # only the link-out: both PR urls were refused
    assert "#99" in body and "#100" in body


def test_pull_links_only_for_this_repository(env):
    env.prs(
        [
            {"number": 1, "title": "mine", "headRefName": "a", "isDraft": False, "reviewDecision": "",
             "updatedAt": "2026-12-01T10:00:00Z", "url": "https://github.com/acme/widgets/pull/1",
             "author": {"login": "u"}},
            {"number": 2, "title": "other repo", "headRefName": "a", "isDraft": False, "reviewDecision": "",
             "updatedAt": "2026-12-01T10:00:00Z", "url": "https://github.com/someone/else/pull/2",
             "author": {"login": "u"}},
        ]
    )  # fmt: skip
    links = hrefs(partial()[1])
    assert "https://github.com/acme/widgets/pull/1" in links
    assert not any("someone/else" in x for x in links)


def test_fragment_contract(env):
    status, body, r = partial()
    assert status == 200 and "<html" not in body and "HX-Request" in r["Vary"]
    status, body, r = get(FRAGMENT)  # no HX-Request: a whole page with a way back
    assert status == 200 and "<html" in body and "← Pull requests" in body
    assert 'href="/projects/pa/pulls/"' in body and "<table" in body
    assert "HX-Request" in r["Vary"]
    assert get("/projects/nope/pulls/")[0] == 404
    assert get("/projects/nope/pulls/panels/github/")[0] == 404
    assert get("/projects/pa/pulls/panels/nope/")[0] == 404
    assert get("/projects/pa/pulls/panels/nope/", HTTP_HX_REQUEST="true")[0] == 404
    assert get("/teams/alpha/pulls/")[0] == 404  # a project tab only


def test_the_panel_is_wrapped_and_has_its_own_stylesheet(env):
    body = partial()[1]
    assert "<div hx-disable>" in body and 'class="prj-pulls-panels"' in body
    status, page, _ = get(PAGE)
    assert "/plugins/github.css" in page
    status, css, _ = get("/plugins/github.css")
    assert status == 200 and ".prj-github-table" in css


def test_post_is_refused(env):
    from django.test import Client

    from prunejuice.web.prj_web_console import make_app

    make_app()
    assert Client().post(FRAGMENT, HTTP_HOST="127.0.0.1").status_code == 405
    assert env.calls() == []


def test_every_tab_a_project_frame_shows_is_reachable(tmp_path, monkeypatch, fake_gh, repo_with_origin):
    """The Journal and Pull requests frames link only to tabs that exist for that project: github only
    (pa), a fake plugin that declares the journal slot only (pb), neither (pc)."""
    for n in ("pa", "pb", "pc"):
        repo_with_origin(name=n)
    extra = (
        '[teams.charlie]\nname = "Charlie"\nhomes = ["/nowhere/h/charlie"]\nplugins = []\n'
        f'[projects.pc]\nteam = "charlie"\nname = "PC"\nrepo = "{tmp_path}/repos/pc"\nkind = "worktree"\n'
        'ownership = "own"\n'
    )
    cat = tmp_path / "catalog.toml"
    cat.write_text(
        catalog_text(
            str(tmp_path / "homes"), str(tmp_path / "repos"), a_plugins='["github"]', b_plugins='["jr"]',
            extra=extra,
        )
    )  # fmt: skip
    monkeypatch.setenv("PRJ_CATALOG", str(cat))
    import prunejuice_github.plugin as github_plugin

    journal = plugin(web_slots=lambda: {"journal"}, web_panels=lambda ctx, page, view: [])
    install(monkeypatch, FakeEP("github", github_plugin), FakeEP("jr", journal), load="github,jr")

    def tabs(url):
        status, body, _ = get(url)
        assert status == 200, url
        return {x for x in ("journal", "pulls") if f'href="/projects/{url.split("/")[2]}/{x}/"' in body}

    assert tabs("/projects/pa/pulls/") == {"pulls"}  # no Journal link on the page that has no Journal
    assert tabs("/projects/pa/") == {"pulls"}
    assert tabs("/projects/pb/journal/") == {"journal"}  # nor a Pull requests link here
    assert tabs("/projects/pb/") == {"journal"}
    assert tabs("/projects/pc/") == set()
    for url in (
        "/projects/pa/journal/",
        "/projects/pb/pulls/",
        "/projects/pc/journal/",
        "/projects/pc/pulls/",
    ):
        assert get(url)[0] == 404
