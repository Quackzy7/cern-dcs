"""Point generated HTML documents at their HTML siblings, not Markdown sources."""

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import re


DOCS = Path(__file__).resolve().parent
HREF = re.compile(r'href="([^"]+)"')


def rewrite_target(target: str) -> str:
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or not parts.path.lower().endswith(".md"):
        return target

    markdown_path = (DOCS / parts.path).resolve()
    html_path = (
        markdown_path.with_name("index.html")
        if markdown_path.name.lower() == "readme.md"
        else markdown_path.with_suffix(".html")
    )
    if not html_path.exists():
        return target

    new_path = (
        parts.path[:-len("README.md")] + "index.html"
        if markdown_path.name.lower() == "readme.md"
        else parts.path[:-3] + ".html"
    )
    return urlunsplit(parts._replace(path=new_path))


changed_files = 0
for page in DOCS.glob("*.html"):
    source = page.read_text(encoding="utf-8")
    updated = HREF.sub(lambda match: f'href="{rewrite_target(match.group(1))}"', source)
    if updated != source:
        page.write_text(updated, encoding="utf-8")
        changed_files += 1

print(f"Rewrote Markdown cross-links in {changed_files} generated HTML file(s).")
