"""Tests for scraper/fetch.py. No network: requests go to a fake session."""

import pytest
import requests

from scraper.fetch import cache_path, check_allowed, fetch_all, read_urls

BASE = "https://artsci.calendar.utoronto.ca"


class FakeResponse:
    def __init__(self, content=b"<html></html>", error=None):
        self.content = content
        self._error = error

    def raise_for_status(self):
        if self._error:
            raise self._error


class FakeSession:
    def __init__(self, failing=()):
        self.requested = []
        self.failing = set(failing)

    def get(self, url, timeout):
        self.requested.append(url)
        if url in self.failing:
            return FakeResponse(error=requests.HTTPError("404"))
        return FakeResponse(content=f"<html>{url}</html>".encode())


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/course-enrolment",
        "http://artsci.calendar.utoronto.ca/course-enrolment",
        f"{BASE}/admin/config",
        f"{BASE}/user/login",
        f"{BASE}/search/node",
        f"{BASE}/course-search",
        f"{BASE}/course-enrolment?page=2",
    ],
)
def test_disallowed_addresses_are_refused(url):
    with pytest.raises(ValueError):
        check_allowed(url)


def test_every_seed_address_is_allowed():
    for url in read_urls():
        check_allowed(url)


def test_cache_path_flattens_the_address_path(tmp_path):
    assert cache_path(f"{BASE}/section/Computer-Science", tmp_path).name == "section__Computer-Science.html"


def test_cached_pages_are_skipped_and_requests_are_spaced(tmp_path):
    urls = [f"{BASE}/fees", f"{BASE}/graduation", f"{BASE}/glossary-terms"]
    cache_path(urls[0], tmp_path).write_bytes(b"already here")
    session, sleeps = FakeSession(), []

    failed = fetch_all(urls, session, tmp_path, delay=1.0, sleep=sleeps.append)

    assert failed == []
    assert session.requested == urls[1:]
    assert sleeps == [1.0]  # one wait, between the two real requests
    assert cache_path(urls[0], tmp_path).read_bytes() == b"already here"
    assert cache_path(urls[2], tmp_path).read_bytes() == f"<html>{urls[2]}</html>".encode()


def test_a_bad_address_stops_the_run_before_any_request(tmp_path):
    session = FakeSession()
    with pytest.raises(ValueError):
        fetch_all([f"{BASE}/fees", f"{BASE}/search/node"], session, tmp_path, sleep=lambda s: None)
    assert session.requested == []


def test_failed_fetch_is_reported_and_not_cached(tmp_path):
    url = f"{BASE}/fees"
    failed = fetch_all([url], FakeSession(failing=[url]), tmp_path, sleep=lambda s: None)
    assert failed == [url]
    assert not cache_path(url, tmp_path).exists()
