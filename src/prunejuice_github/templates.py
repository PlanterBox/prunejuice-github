# ruff: noqa: E501  (template strings)
"""The Pull requests panel (ADR-034). Core lints it and renders it with autoescape on over cleaned data."""

PULLS = """{% load prj_web_console %}<section class="prj-github">
{% if data.state == "ok" %}
{% if data.rows %}<table class="table table-sm prj-github-table">
<thead><tr><th>#</th><th>Title</th><th>Branch</th><th>Author</th><th>Review</th><th>Updated</th></tr></thead>
<tbody>
{% for p in data.rows %}<tr>
<td>{% if p.href %}<a href="{{ p.href|safe_url }}" rel="noopener noreferrer nofollow" referrerpolicy="no-referrer">#{{ p.number }}</a>{% else %}#{{ p.number }}{% endif %}</td>
<td>{{ p.title }}{% if p.draft %} <span class="badge prj-github-draft">draft</span>{% endif %}</td>
<td><code>{{ p.branch }}</code></td>
<td>{{ p.author }}</td>
<td>{% if p.review %}<span class="badge text-bg-{{ p.review_css }}">{{ p.review }}</span>{% endif %}</td>
<td>{% if p.updated %}<time datetime="{{ p.updated }}" title="{{ p.updated }}">{{ p.updated|ago }}</time>{% endif %}</td>
</tr>
{% endfor %}</tbody>
</table>
{% if data.full %}<p class="muted small">The newest 30 open pull requests. See the rest on GitHub.</p>{% endif %}
{% else %}<p class="muted">No open pull requests in <code>{{ data.repo }}</code>.</p>{% endif %}
{% else %}<p class="prj-github-error" role="alert">{{ data.text }}</p>{% endif %}
{% if data.fallback %}<p class="small"><a href="{{ data.fallback|safe_url }}" rel="noopener noreferrer nofollow" referrerpolicy="no-referrer">{{ data.repo }} pull requests on GitHub</a></p>{% endif %}
</section>
"""

TEMPLATES = {"github/pulls.html": PULLS}
