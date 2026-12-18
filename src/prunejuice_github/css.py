# ruff: noqa: E501  (CSS text)
"""The plugin's stylesheet (`web_css`): every selector carries a `.prj-github` class (ADR-021 lint)."""

CSS = r"""/* Pull requests in prj web (served at /plugins/github.css). */
.prj-github-table { font-size: .875rem; }
.prj-github-table td, .prj-github-table th { vertical-align: top; }
.prj-github-table td:first-child, .prj-github-table td:last-child { white-space: nowrap; }
.prj-github-table code { font-size: .8rem; word-break: break-all; }
.badge.prj-github-draft { background: transparent; color: var(--prj-muted); border: 1px solid var(--prj-rule); }
.prj-github-error { color: #b42318; margin: 0 0 .5rem; }
"""
