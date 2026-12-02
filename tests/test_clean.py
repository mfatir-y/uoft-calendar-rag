"""Tests for scraper/clean.py, on a small hand-written page shaped like a calendar rule page."""

from scraper.clean import clean_page, url_from_cache_name
from scraper.fetch import cache_path

PAGE = b"""<html>
<head>
  <title>Course Enrolment | Faculty of Arts &amp; Science</title>
  <link rel="canonical" href="/course-enrolment">
</head>
<body>
  <header><nav><ul><li>Home</li><li>Rules</li></ul></nav></header>
  <main>
    <h1>Course Enrolment</h1>
    <p>Intro text.</p>
    <h2>Course Load</h2>
    <p>Students may take:</p>
    <ul>
      <li>Up to 6.0 credits
        <ul><li>in fall-winter</li></ul>
      </li>
      <li><p>1.0 credit in summer</p></li>
    </ul>
    <h3>Summer</h3>
    <p>Line one<br>line two.</p>
    <h2>Fees</h2>
    <p>See <a href="/fees">the fees page</a>.<!-- hidden note --></p>
    <nav><ul><li>Inner menu</li></ul></nav>
  </main>
  <footer><p>Land acknowledgement</p></footer>
</body>
</html>"""


def clean(html=PAGE):
    return clean_page(html, "https://artsci.calendar.utoronto.ca/node/16", "2026-12-01")


def test_canonical_url_is_absolute():
    assert clean()["url"] == "https://artsci.calendar.utoronto.ca/course-enrolment"


def test_falls_back_to_cache_address_without_canonical_link():
    page = clean(PAGE.replace(b'<link rel="canonical" href="/course-enrolment">', b""))
    assert page["url"] == "https://artsci.calendar.utoronto.ca/node/16"


def test_title_comes_from_h1():
    assert clean()["title"] == "Course Enrolment"


def test_heading_paths_follow_nesting():
    paths = [s["heading_path"] for s in clean()["sections"]]
    assert paths == [
        ["Course Enrolment"],
        ["Course Enrolment", "Course Load"],
        ["Course Enrolment", "Course Load", "Summer"],
        ["Course Enrolment", "Fees"],
    ]


def test_list_stays_with_its_intro_and_nested_items_are_not_duplicated():
    course_load = clean()["sections"][1]
    assert course_load["blocks"] == [
        {"type": "paragraph", "text": "Students may take:"},
        {"type": "list", "items": ["Up to 6.0 credits", "in fall-winter", "1.0 credit in summer"]},
    ]


def test_inline_links_and_line_breaks_read_cleanly():
    sections = clean()["sections"]
    assert sections[2]["blocks"][0]["text"] == "Line one line two."
    assert sections[3]["blocks"][0]["text"] == "See the fees page."


def test_boilerplate_is_removed():
    text = clean()["text"]
    for boilerplate in ["Home", "Inner menu", "Land acknowledgement", "hidden note"]:
        assert boilerplate not in text


SECTION_PAGE = b"""<html><body>
  <footer>Site footer</footer>
  <div role="main">
    <h1>Computer Science</h1>
    <p>Introduction.</p>
    <div class="view">
      <footer class="view-footer">
        <div class="view">
          <header class="view-header"><h2>Computer Science Programs</h2></header>
          <h3>Computer Science Major (ASMAJ1689)</h3>
          <p>Completion requirements text.</p>
        </div>
      </footer>
    </div>
  </div>
</body></html>"""


def test_views_header_and_footer_inside_content_are_kept():
    # Drupal Views put a section page's program listing in <footer class="view-footer">.
    page = clean(SECTION_PAGE)
    assert "Completion requirements text." in page["text"]
    assert "Site footer" not in page["text"]
    assert page["sections"][-1]["heading_path"] == [
        "Computer Science",
        "Computer Science Programs",
        "Computer Science Major (ASMAJ1689)",
    ]


COURSE_PAGE = b"""<html><body><div role="main">
  <h1>Computer Science</h1>
  <h3><div>CSC111H1 - Foundations of Computer Science II</div></h3>
  <span class="views-field"><strong class="views-label">Hours: </strong><span class="field-content">36L/24T </span></span>
  <div class="views-field"><div class="field-content"><p>A continuation of <a href="/course/CSC110Y1">CSC110Y1</a>.</p></div></div>
  <span class="views-field"><strong class="views-label">Prerequisite: </strong><span class="field-content"><a href="/course/CSC110Y1">CSC110Y1</a> (70% or higher)</span></span><br>
  <div class="views-field"><strong class="views-label">Completion Requirements:</strong><ul><li>4.0 credits</li></ul></div>
</div></body></html>"""


def test_course_fields_become_paragraphs_with_their_labels():
    course = clean(COURSE_PAGE)["sections"][-1]
    assert course["heading_path"] == ["Computer Science", "CSC111H1 - Foundations of Computer Science II"]
    assert course["blocks"] == [
        {"type": "paragraph", "text": "Hours: 36L/24T"},
        {"type": "paragraph", "text": "A continuation of CSC110Y1."},
        {"type": "paragraph", "text": "Prerequisite: CSC110Y1 (70% or higher)"},
        {"type": "paragraph", "text": "Completion Requirements:"},
        {"type": "list", "items": ["4.0 credits"]},
    ]


def test_header_and_footer_are_stripped_when_reading_the_whole_body():
    page = clean(b"<html><body><header><p>Menu</p></header><p>Body text.</p><footer><p>Footer</p></footer></body></html>")
    assert page["text"] == "Body text."


def test_record_fields():
    page = clean()
    assert page["calendar_year"] == "2026-27"
    assert page["scraped_at"] == "2026-12-01"
    assert page["content_hash"].startswith("sha256:")
    assert page["content_hash"] == clean()["content_hash"]


def test_cache_name_round_trips_to_address():
    for url in [
        "https://artsci.calendar.utoronto.ca/course-enrolment",
        "https://artsci.calendar.utoronto.ca/section/Computer-Science",
    ]:
        assert url_from_cache_name(cache_path(url).name) == url
