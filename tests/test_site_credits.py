"""Guard hand-written credits on the site.

docs/index.html is rebuilt from docs/template.html by scripts/build_dashboard.py
(also by the automatic data refresh). Anything written only into index.html is
wiped on the next rebuild, which already happened once (Dec 3, 2026: the Marco
Dozza reviewer credit). These checks make sure the credits live in the template.
"""
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"

REQUIRED = [
    "Marco Dozza, Chalmers University of Technology",  # outside reviewer, permission Dec 1, 2026
    'id="used"',  # "Where NEISS-AI has been used" section
    'data-goatcounter-click="star-on-github"',  # Star link in footer
    "path:'download-'+m[1]",  # counts PDF/CSV/Excel/citation-file downloads
    "Get the 2026 numbers first",  # sign-up next to the fact sheets
]


def test_credits_are_in_template():
    template = (DOCS / "template.html").read_text(encoding="utf8")
    for text in REQUIRED:
        assert text in template, f"missing from docs/template.html: {text}"


def test_credits_are_on_live_page():
    page = (DOCS / "index.html").read_text(encoding="utf8")
    for text in REQUIRED:
        assert text in page, f"missing from docs/index.html: {text}"
