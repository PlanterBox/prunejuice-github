# prunejuice-github

Adds a **Pull requests** tab to a project's page in `prj web`: the open pull requests of the project's GitHub repository, from `gh`,
loaded live when the tab is opened. See ADR-034 in the [prunejuice](https://github.com/PlanterBox/prunejuice) repo (`docs/decisions/034-github-plugin-and-pull-requests-tab.md`).

- **Opt in per team.** The tab exists only for projects whose team lists `github` (`plugins = ["github"]` in the catalog). Other teams
  never run `gh`.
- **Needs** the GitHub CLI (`gh`) on `PATH` and signed in (`gh auth login`, or `GH_TOKEN`). Without it the tab says so, in prj's words,
  and links to the repository's pull requests on GitHub.
- **Which repository:** the project repo's `origin`, if it is on github.com (https or ssh). Any other host shows "not a github.com
  repository".
- **Not cached:** every load of the tab runs one `gh pr list --repo <owner>/<name> --state open --limit 30 --json …` (4.2 s budget).
  Reload to refresh. gh's own messages are never shown on the page.
- No commands, no properties, no AGENTS.md section; nothing happens unless the tab is opened.

## Install

PruneJuice is private and not on PyPI, so install it from a checkout or the git URL.

```sh
# from local checkouts of both repos (--no-sources: use the local prunejuice, not the git source in pyproject)
uv tool install --no-sources --editable "/path/to/prunejuice[web]" --with-editable /path/to/prunejuice-github

# or from git
uv tool install "prunejuice[web] @ git+https://github.com/PlanterBox/prunejuice" \
  --with "prunejuice-github @ git+https://github.com/PlanterBox/prunejuice-github"
```

Check with `prj plugins`. `PRJ_GH_BIN` points at another binary (the tests use an emulator; the real gh is never run by
the suite).

## Develop

```sh
uv sync && uv run pytest && uv run ruff check .
```

`pyproject.toml` takes `prunejuice` from a git branch (`[tool.uv.sources]`). Tests use `prunejuice.testing` and a `gh`
emulator (`tests/fake_gh.py`).

License: MIT.
