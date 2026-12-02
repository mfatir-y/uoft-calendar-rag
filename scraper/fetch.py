"""Download each address in urls.txt, at most one request per second, and cache the raw HTML in data/raw/.

Run with: python -m scraper.fetch
"""

from __future__ import annotations

import os
import sys
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parent.parent
URLS_FILE = ROOT / "scraper" / "urls.txt"
RAW_DIR = ROOT / "data" / "raw"
CONFIG_FILE = ROOT / "config.toml"

ALLOWED_HOST = "artsci.calendar.utoronto.ca"
DISALLOWED_PREFIXES = ("/admin", "/user")  # disallowed by robots.txt; /search is caught below
TIMEOUT_SECONDS = 30


def read_urls(path: Path = URLS_FILE) -> list[str]:
    """Return the addresses in urls.txt, skipping blank lines and # comments."""
    urls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(line)
    return urls


def check_allowed(url: str) -> None:
    """Raise ValueError if the scraping rules forbid fetching this address."""
    parts = urlparse(url)
    path = parts.path.lower()
    if parts.scheme != "https" or parts.netloc != ALLOWED_HOST:
        raise ValueError(f"not an https address on {ALLOWED_HOST}: {url}")
    if any(path == p or path.startswith(p + "/") for p in DISALLOWED_PREFIXES):
        raise ValueError(f"disallowed by robots.txt: {url}")
    if "search" in path:
        raise ValueError(f"search pages are never fetched: {url}")
    if parts.query:
        raise ValueError(f"addresses with a query string are never fetched: {url}")


def cache_path(url: str, raw_dir: Path = RAW_DIR) -> Path:
    """Map an address to its cache file: /section/Computer-Science -> section__Computer-Science.html."""
    path = urlparse(url).path.strip("/")
    return raw_dir / f"{path.replace('/', '__') or 'index'}.html"


def user_agent(contact: str) -> str:
    return f"uoft-calendar-rag/0.1 (student learning project; contact: {contact})"


def fetch_all(
    urls: list[str],
    session: requests.Session,
    raw_dir: Path = RAW_DIR,
    delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> list[str]:
    """Fetch every address not already cached, waiting `delay` seconds between requests.

    Every address is checked before anything is fetched. Returns the addresses that failed.
    """
    for url in urls:
        check_allowed(url)

    raw_dir.mkdir(parents=True, exist_ok=True)
    failed = []
    made_request = False
    for url in urls:
        target = cache_path(url, raw_dir)
        if target.exists():
            print(f"cached   {url}")
            continue

        if made_request:
            sleep(delay)
        made_request = True

        try:
            response = session.get(url, timeout=TIMEOUT_SECONDS)
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"FAILED   {url}: {exc}")
            failed.append(url)
            continue

        # Write to a temporary file first, so an interrupted run never leaves
        # a half-written page that later runs would treat as cached.
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(response.content)
        tmp.replace(target)
        print(f"fetched  {url}")
    return failed


def main() -> int:
    with open(CONFIG_FILE, "rb") as f:
        config = tomllib.load(f)["scraper"]

    contact = os.environ.get("SCRAPER_CONTACT", "").strip() or config.get("contact", "").strip()
    if not contact:
        print(
            "No contact address for the User-Agent. Set [scraper] contact in config.toml, "
            "or the SCRAPER_CONTACT environment variable.",
            file=sys.stderr,
        )
        return 1

    session = requests.Session()
    session.headers["User-Agent"] = user_agent(contact)
    failed = fetch_all(read_urls(), session, delay=config["request_delay_seconds"])
    if failed:
        print(f"{len(failed)} address(es) failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
