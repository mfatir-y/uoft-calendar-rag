"""Strip boilerplate from cached HTML and write one record per page (canonical URL, title, sections, text) to data/pages.json.

Rough first version. Known gaps, to fix later:
- Program-area pages mark "Enrolment Requirements" and "Completion Requirements"
  in bold, not as headings, so they do not appear in heading paths yet (#8).
- Boilerplate inside the content area (e.g. a contact block) is not removed yet.
- Text that sits directly in a <div>, outside any <p> or <li>, is not picked up.

Run with: python -m scraper.clean
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment, Tag

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PAGES_FILE = ROOT / "data" / "pages.json"

BASE_URL = "https://artsci.calendar.utoronto.ca/"
CALENDAR_YEAR = "2026-27"

# Tried in order; the first match is the page's content area.
CONTENT_SELECTORS = ["main", "[role=main]", "#main-content", "#content", ".region-content"]
# Removed from inside the content area before it is read.
STRIP_TAGS = ["script", "style", "noscript", "nav", "aside", "form", "iframe", "svg", "button"]
# Removed only when no content area is found and the whole <body> is read. Inside
# the content area they must stay: Drupal Views put a section page's program and
# course listings in <footer class="view-footer"> and their headings in
# <header class="view-header">.
PAGE_CHROME_TAGS = ["header", "footer"]
HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]

_WHITESPACE = re.compile(r"\s+")


def _squash(text: str) -> str:
    """Drop zero-width spaces (the site puts them after slashes) and collapse runs of whitespace."""
    return _WHITESPACE.sub(" ", text.replace("\u200b", "")).strip()


def url_from_cache_name(filename: str) -> str:
    """Inverse of fetch.cache_path: section__Computer-Science.html -> .../section/Computer-Science."""
    stem = filename.removesuffix(".html")
    return urljoin(BASE_URL, "" if stem == "index" else stem.replace("__", "/"))


def canonical_url(soup: BeautifulSoup, fallback: str) -> str:
    """The page's canonical address, so /node/16 and /course-enrolment become one record."""
    link = soup.find("link", rel="canonical")
    if link and link.get("href"):
        return urljoin(BASE_URL, link["href"])
    return fallback


def content_area(soup: BeautifulSoup) -> Tag:
    for selector in CONTENT_SELECTORS:
        found = soup.select_one(selector)
        if found:
            return found
    return soup.body or soup


def page_title(soup: BeautifulSoup, content: Tag) -> str:
    """The <h1> inside the content area, else the <title> tag without the site name."""
    h1 = content.find("h1")
    if h1 and _squash(h1.get_text()):
        return _squash(h1.get_text())
    if soup.title and soup.title.string:
        return _squash(soup.title.string.split("|")[0])
    return ""


def _strip_boilerplate(content: Tag, whole_page: bool) -> None:
    for tag in content.find_all(STRIP_TAGS + (PAGE_CHROME_TAGS if whole_page else [])):
        if not tag.decomposed:  # already gone if an outer stripped tag held it
            tag.decompose()
    for comment in content.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    for br in content.find_all("br"):
        br.replace_with("\n")


def _list_item_text(li: Tag) -> str:
    """Text of a list item, leaving out any list nested inside it (those items are read separately)."""
    own = [s for s in li.find_all(string=True) if s.find_parent("li") is li]
    return _squash("".join(own))


def _is_views_field(tag: Tag) -> bool:
    """Drupal Views wrap each field of a listing, e.g. a course's "Prerequisite:" and its value."""
    return "views-field" in (tag.get("class") or [])


def _wanted(tag: Tag) -> bool:
    return tag.name in HEADINGS or tag.name in ("p", "li") or _is_views_field(tag)


def extract_sections(content: Tag, title: str) -> list[dict]:
    """Walk headings, paragraphs and list items in order, grouping them into sections.

    A stack of open headings gives each section its heading path: a heading at
    level n closes every open heading at level n or deeper, then opens itself.
    """
    stack: list[tuple[int, str]] = [(1, title)]
    current = {"heading_path": [title], "blocks": []}
    sections = [current]
    previous_was_list_item = False

    for el in content.find_all(_wanted):
        if _is_views_field(el):
            if el.find_parent(["p", "li"]):  # read as part of that paragraph or list item
                continue
            if el.find(["p", "li"] + HEADINGS):
                # Its paragraphs are read on their own; keep just its label, if any.
                label = el.find(class_="views-label", recursive=False)
                text = _squash(label.get_text()) if label else ""
            else:
                text = _squash(el.get_text())  # e.g. "Prerequisite: CSC110Y1 (70% or higher)"
            if text:
                current["blocks"].append({"type": "paragraph", "text": text})
                previous_was_list_item = False

        elif el.name in HEADINGS:
            text = _squash(el.get_text())
            level = int(el.name[1])
            if not text or level == 1:  # the h1 is the title, already the root of every path
                continue
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, text))
            current = {"heading_path": [t for _, t in stack], "blocks": []}
            sections.append(current)
            previous_was_list_item = False

        elif el.name == "p":
            if el.find_parent("li"):  # read as part of its list item
                continue
            text = _squash(el.get_text())
            if text:
                current["blocks"].append({"type": "paragraph", "text": text})
                previous_was_list_item = False

        else:  # li
            text = _list_item_text(el)
            if not text:
                continue
            blocks = current["blocks"]
            if previous_was_list_item and blocks and blocks[-1]["type"] == "list":
                blocks[-1]["items"].append(text)
            else:
                blocks.append({"type": "list", "items": [text]})
            previous_was_list_item = True

    return [s for s in sections if s["blocks"]]


def _block_text(block: dict) -> str:
    return block["text"] if block["type"] == "paragraph" else "\n".join(block["items"])


def clean_page(html: bytes, fallback_url: str, scraped_at: str) -> dict:
    """Turn one cached page into a pages.json record."""
    soup = BeautifulSoup(html, "html.parser")
    url = canonical_url(soup, fallback_url)
    content = content_area(soup)
    title = page_title(soup, content)
    _strip_boilerplate(content, whole_page=content is soup.body or content is soup)
    sections = extract_sections(content, title)
    text = "\n".join(_block_text(b) for s in sections for b in s["blocks"])
    return {
        "url": url,
        "title": title,
        "calendar_year": CALENDAR_YEAR,
        "scraped_at": scraped_at,
        "content_hash": "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "sections": sections,
        "text": text,
    }


def main() -> int:
    files = sorted(RAW_DIR.glob("*.html"))
    if not files:
        print("No cached pages in data/raw/. Run python -m scraper.fetch first.", file=sys.stderr)
        return 1

    pages = []
    seen: dict[str, str] = {}
    for f in files:
        scraped_at = datetime.fromtimestamp(f.stat().st_mtime, tz=UTC).date().isoformat()
        page = clean_page(f.read_bytes(), url_from_cache_name(f.name), scraped_at)
        if page["url"] in seen:
            print(f"skipped  {f.name}: same canonical page as {seen[page['url']]}")
            continue
        seen[page["url"]] = f.name
        pages.append(page)
        flag = "  <-- no sections found, check CONTENT_SELECTORS" if not page["sections"] else ""
        print(f"{len(page['sections']):4d} sections {len(page['text']):8,d} chars  {page['title']}{flag}")

    PAGES_FILE.write_text(json.dumps(pages, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(pages)} pages to {PAGES_FILE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
