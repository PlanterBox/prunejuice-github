"""prunejuice-github (ADR-034): a project's open pull requests in the `prj web` Pull requests tab.

The one thing it does is `web_panels(ctx, page, "pulls")` on a project page: it runs `gh pr list` live, in
its own bounded subprocess, inside the tab's lazily loaded panel. It applies only to teams that list it.
"""

from __future__ import annotations

from prunejuice.plugins import hookimpl

PRUNEJUICE_API = 1


@hookimpl
def web_slots():
    """Pull requests, and nothing else: no Overview section, no Context block, no Journal card."""
    return {"pulls"}


@hookimpl
def web_panels(ctx, page, view):
    from . import view as pulls

    return pulls.page_panels(ctx, page, view)


@hookimpl
def web_templates():
    from .templates import TEMPLATES

    return TEMPLATES


@hookimpl
def web_css():
    from .css import CSS

    return CSS
