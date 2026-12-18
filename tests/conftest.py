"""Fixtures for prunejuice-github: the real plugin is loaded (opt-in over the core suite's `PRJ_LOAD_PLUGINS=""`),
and `fake_gh` puts a `gh` emulator behind `$PRJ_GH_BIN`. The real gh is never run."""

from __future__ import annotations

import json
import stat
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent


@pytest.fixture(autouse=True)
def _github_plugin(_no_plugins, monkeypatch):
    from prunejuice import plugins

    monkeypatch.setenv("PRJ_LOAD_PLUGINS", "github")
    plugins.reset()
    yield
    plugins.reset()


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    exe = tmp_path / "bin" / "gh"
    exe.parent.mkdir(exist_ok=True)
    exe.write_text(
        f"#!{sys.executable}\nimport runpy\nrunpy.run_path({str(HERE / 'fake_gh.py')!r}, run_name='__main__')\n"
    )
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "gh-calls.jsonl"
    monkeypatch.setenv("PRJ_GH_BIN", str(exe))
    monkeypatch.setenv("FAKE_GH_LOG", str(log))
    for k in ("FAKE_GH_MODE", "FAKE_GH_PRS", "FAKE_GH_PIDFILE"):
        monkeypatch.delenv(k, raising=False)

    class Fake:
        path = exe

        def calls(self) -> list[dict]:
            return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

        def mode(self, mode: str) -> None:
            monkeypatch.setenv("FAKE_GH_MODE", mode)

        def prs(self, prs: list) -> None:
            f = tmp_path / "prs.json"
            f.write_text(json.dumps(prs))
            monkeypatch.setenv("FAKE_GH_PRS", str(f))

    return Fake()


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo_with_origin(tmp_path):
    """A repo on disk whose origin is a github.com URL."""

    def make(url: str = "https://github.com/acme/widgets.git", name: str = "pa") -> Path:
        r = tmp_path / "repos" / name
        r.mkdir(parents=True)
        git(r, "init", "-q")
        if url:
            git(r, "remote", "add", "origin", url)
        return r

    return make
