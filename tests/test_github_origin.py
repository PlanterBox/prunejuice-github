"""The origin URL's owner/name: github.com only, in its ssh and https forms (ADR-034)."""

from __future__ import annotations

import pytest

from prunejuice_github.gh import parse_origin


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/acme/widgets",
        "https://github.com/acme/widgets.git",
        "https://github.com/acme/widgets/",
        "http://github.com/acme/widgets.git",
        "https://HTTPS-User:tok@github.com/acme/widgets.git",
        "git@github.com:acme/widgets.git",
        "git@github.com:acme/widgets",
        "ssh://git@github.com/acme/widgets.git",
        "ssh://git@github.com:22/acme/widgets.git",
        "git://github.com/acme/widgets.git",
        "git@github.com:acme/widgets/",
    ],
)
def test_github_forms(url):
    assert parse_origin(url) == ("acme", "widgets")


def test_dots_and_dashes_in_names():
    assert parse_origin("git@github.com:Acme-Co/my.repo-x_1.git") == ("Acme-Co", "my.repo-x_1")


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "garbage",
        "/local/path/repo",
        "https://github.example.com/acme/widgets.git",  # an enterprise host
        "git@ghe.corp.example:acme/widgets.git",
        "https://gitlab.com/acme/widgets",
        "https://github.com/acme",
        "https://github.com/acme/widgets/extra",
        "https://github.com/acme/..",
        "https://github.com/acme/.git",
        "https://github.com//widgets",
        "https://github.com/-acme/widgets",
        "https://evil.example/github.com/acme/widgets",
        "https://github.com.evil.example/acme/widgets",
        "https://github.com/acme/wid gets",
        "https://github.com/acme/widgets\n--upload-pack=x",
        "git@github.com:acme/widgets.git; rm -rf /",
        "https://github.com/" + "a" * 400 + "/b",
        "https://www.github.com/acme/widgets",
        "https://github.com:443/acme/widgets",  # a port only on ssh://
        "http://github.com:8080/acme/widgets",
        "https://GitHub.com/acme/widgets",  # the host is exactly github.com
        "https://github.com/\uff41cme/widgets",  # non-ASCII look-alikes
        "https://github.com/acme/wid\u017fets",
        "https://github.com/acme/\u0661repo",
        "ssh://git@github.com:\u0662\u0662/acme/widgets",
        "https://github.com/acme/-widgets",
        "https://github.com/acme/.widgets",
        "git@github.com:acme",
        "git@github.com:/acme/widgets",
        "@github.com:acme/widgets",
        "ssh://github.com:acme/widgets",
        "ftp://github.com/acme/widgets",
        "https://github.com/acme/widgets?x=1",
    ],
)
def test_everything_else_is_not_github(url):
    assert parse_origin(url) is None
