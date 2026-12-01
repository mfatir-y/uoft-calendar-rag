# Issues: weeks 1 and 2

Created on GitHub in this order, rag-first. Numbers match the GitHub issues.
Issue #1 is the only prerequisite for the rag work.

Already done in the project skeleton: `scraper/urls.txt` holds the 16 seed
addresses, so the plan's "copy the starting list" step has no issue.

---

## Do first: the pages.json contract

### #1. Define the pages.json format and commit a hand-made sample

**Labels:** `week-1`, `scraper`

`data/pages.json` is the hand-off between the scraper and everything in
`rag/`. Fix its shape now and commit a small sample, so chunker work can start
before the scraper is finished.

**Do this first and keep it quick:** it is the only thing the rag issues
depend on. A sample that covers the cases below is enough. It does not need
to be polished.

The plan asks for one record per page with canonical URL, title, heading tree,
text, scrape date, content hash and calendar year. A starting point to agree
on or change:

```json
[
  {
    "url": "https://artsci.calendar.utoronto.ca/course-enrolment",
    "title": "Course Enrolment",
    "calendar_year": "2026-27",
    "scraped_at": "2026-11-20",
    "content_hash": "sha256:…",
    "sections": [
      {
        "heading": "Course Load",
        "level": 2,
        "blocks": [
          {"type": "paragraph", "text": "…"},
          {"type": "list", "items": ["…", "…"]}
        ],
        "children": []
      }
    ]
  }
]
```

Points to settle while writing it down:

- `url` is always the canonical URL, never the `/node/NN` form.
- Paragraphs and lists are kept as separate typed blocks, so the chunker can
  keep a list together with the sentence that introduces it.
- How program-area pages are represented: each program title (which carries
  its code) as a heading, with the bold "Enrolment Requirements" and
  "Completion Requirements" as headings one level below it.
- Whether `text` (the page's full plain text) is stored as well as the
  sections, or derived from them.

**Done when**

- [ ] The format is written up in `docs/pages-format.md`: every field, its
      type, and whether it is required.
- [ ] `tests/fixtures/sample_pages.json` holds 2–3 hand-made pages with short
      excerpts from real calendar pages, including:
  - [ ] a rule page with a list and its introducing sentence
  - [ ] a program-area page with a program title and its enrolment and
        completion requirements
  - [ ] headings nested at least three levels deep
  - [ ] one section long enough (over 450 tokens) that the chunker must split it
- [ ] A test loads the sample and checks every record against the documented
      format (required fields present, types right, `url` canonical).

---

## RAG pipeline (week 2 in the plan, built first)

### #2. Chunk pages into heading-aware chunks

**Labels:** `week-2`, `rag`

Write `rag/chunker.py` to turn `pages.json` into `data/chunks.jsonl`. Split
on headings first, then pack paragraphs and list items into chunks up to the
token cap. Overlap only where one section is split in two. Prepend each
chunk's heading path to its text. Can start on the sample from issue #1
before the scraper is done.

Depends on: #1.

**Done when**

- [ ] Every chunk is at most 450 tokens, counted with the bge-small-en-v1.5
      tokenizer, heading path included. The cap and overlap are read from
      `config.toml`.
- [ ] Every chunk stores its canonical URL, page title, heading path (such as
      "Rules and Regulations > Course Enrolment > Course Load") and calendar
      year.
- [ ] A list is never separated from its introducing sentence unless the list
      alone exceeds the cap.
- [ ] Overlap of about 50 tokens appears only between pieces of one split
      section, never across sections.
- [ ] Each chunk has a stable ID.
- [ ] Tests on `tests/fixtures/sample_pages.json` cover the token cap, heading
      paths, list handling and overlap.

---

### #3. Embed chunks and search them with a dot product

**Labels:** `week-2`, `rag`

Write `rag/embedder.py` to embed every chunk and save the normalized vectors
as `data/embeddings.npy`. Write `rag/vector_index.py` to load that matrix and
return the top-k chunks for a query by dot product.

Depends on: #2.

**Done when**

- [ ] `embeddings.npy` has one row per line of `chunks.jsonl`, in the same
      order, and every row has length 1.
- [ ] Search embeds the query, takes the dot product with the matrix, and
      returns the top-k chunks with their scores, using `top_k` from
      `config.toml`.
- [ ] Whether the bge query prefix is used is a single setting, recorded for
      the baseline (week 3 tests it on and off).
- [ ] The model is loaded once per process.
- [ ] Tests on a tiny hand-made matrix check the top-k order and scores, with
      no model download.

---

### #4. Build the numbered prompt and generate an answer

**Labels:** `week-2`, `rag`

Write `rag/generate.py`: number the top 5 chunks in a prompt, instruct the
model to answer only from them and cite like [1], and reply with one fixed
sentence when the answer is missing. Call Ollama with the model from
`config.toml`. Checking citations in code is week 4, not here.

Depends on: #3.

**Done when**

- [ ] The prompt numbers each chunk and shows its page title and heading path.
- [ ] The fixed refusal sentence is defined in one place, so the eval can
      match on it.
- [ ] Ollama is called with the model name from `config.toml`, and a clear
      error is shown if Ollama is not running.
- [ ] Tests check prompt assembly on hand-made chunks, with no LLM call.

---

### #5. Answer questions from the command line

**Labels:** `week-2`, `rag`

Write `rag/ask.py` to tie retrieval and generation together.

Depends on: #4.

**Done when**

- [ ] `python -m rag.ask "question"` prints a cited answer (week 2 finish
      line).
- [ ] Below the answer, each cited number is listed with its page title and
      canonical URL.
- [ ] A question the calendar cannot answer prints the fixed refusal sentence.
- [ ] A test runs the CLI with retrieval and the LLM replaced by stubs.

---

## Scraper (week 1)

### #6. Fetch and cache the seed pages

**Labels:** `week-1`, `scraper`

Write `scraper/fetch.py` to download every address in `scraper/urls.txt` into
`data/raw/`, following the scraping rules in `CLAUDE.md`.

**Done when**

- [ ] All 16 seed pages are cached in `data/raw/`.
- [ ] Requests are at least one second apart, using `request_delay_seconds`
      from `config.toml`.
- [ ] The User-Agent names the project and a contact address.
- [ ] A page that is already cached is not fetched again.
- [ ] Addresses under `/admin/`, `/user/`, `/search/` and the search pages are
      refused, even if they appear in `urls.txt`.
- [ ] Tests, with no network access, cover: a disallowed address is refused,
      a cached page is not re-fetched, and the delay is applied between
      requests.

---

### #7. Clean rule pages into pages.json

**Labels:** `week-1`, `scraper`

Write `scraper/clean.py` to turn cached HTML into records in the format from
issue #1. Start with the rule pages (the first 13 addresses in `urls.txt`),
which are headings and lists.

Depends on: #1, #6.

**Done when**

- [ ] Navigation, the registrar contact block, the land acknowledgement and
      the footer are stripped.
- [ ] Each record's `url` is read from the page's canonical link, so two
      addresses for the same page produce one record.
- [ ] Every field from `docs/pages-format.md` is filled, including content
      hash and calendar year.
- [ ] Lists stay as list blocks, separate from paragraphs.
- [ ] Runs from the cache only, with no network access.
- [ ] Tests on a saved HTML snippet cover boilerplate removal, canonical URL
      extraction and heading nesting.

---

### #8. Clean program-area pages and check pages.json by eye

**Labels:** `week-1`, `scraper`

Extend `scraper/clean.py` to handle the long program-area pages: Computer
Science, Statistical Sciences and Bachelor of Computer Science. The Computer
Science page is about 300,000 characters on one page, with each program under
a title that carries its code and bold "Enrolment Requirements" and
"Completion Requirements" beneath it.

Depends on: #7.

**Done when**

- [ ] Each program title appears in the heading tree, with its enrolment and
      completion requirements beneath it, as agreed in issue #1.
- [ ] Specialist, Major and Minor requirements of one subject can be told
      apart from their headings alone.
- [ ] `data/pages.json` holds every seed page (week 1 finish line).
- [ ] Three pages have been checked by eye against the browser, including the
      Computer Science page, with any problems fixed or written down (week 1
      finish line).
- [ ] A test on a saved excerpt of the Computer Science page checks that
      program titles and their requirement headings land in the right place.

---

### #9. Print candidate links from the Program Areas A-Z page

**Labels:** `week-1`, `scraper`

Write `scraper/discover.py`: take one index page, find its main content area,
collect every link inside it, turn relative links into full addresses, and
print those on the calendar's own host.

**Decide before starting:** `CLAUDE.md` says to fetch only the addresses in
`urls.txt`, but discover needs the index page
(`https://artsci.calendar.utoronto.ca/listing-program-subject-areas`). One
option: `fetch.py` fetches and caches index pages from a separate list, and
`discover.py` reads only from `data/raw/`, so it never makes a request at all.
Record the choice in `CLAUDE.md`.

**Done when**

- [ ] Run on Program Areas A-Z, it prints 114 program-area addresses.
- [ ] It fetches none of the addresses it prints.
- [ ] Only links on `artsci.calendar.utoronto.ca` are printed, with duplicates
      removed.
- [ ] A test on a small saved HTML snippet covers relative-link resolution,
      off-site links being dropped, and links outside the main content area
      being ignored.

---

## Evaluation

### #10. Write the first 20 evaluation questions

**Labels:** `week-1`, `eval`

Write 20 questions into `eval/questions.json` while reading the seed pages,
using the record format in the plan's Evaluation section. Aim for the plan's
mix: mostly direct questions, a few hard ones (course codes, answers spanning
two sections, "no" answers), and a few the calendar cannot answer.

The set is not frozen until issue #11, but write each record as if it were:
copy each reference answer and heading from the live page.

**Done when**

- [ ] `eval/questions.json` holds 20 records (week 1 finish line).
- [ ] Each record has `id`, `type`, `question`, `reference_answer`,
      `gold_url` and `gold_heading`. Unanswerable questions say what their
      gold fields hold (for example `null`).
- [ ] Every `gold_url` is a canonical URL from `urls.txt`.
- [ ] At least one question of each type exists.
- [ ] A test checks every record for required fields, unique ids, a known
      `type`, and a `gold_url` from `urls.txt`.

---

### #11. Finish and freeze the 50-question set

**Labels:** `week-2`, `eval`

Add 30 questions to the 20 from issue #10, split the 50 into development and
held-out sets, and freeze them. After this issue closes, no question or
reference answer in `eval/questions.json` is ever edited.

Depends on: #10.

**Done when**

- [ ] 50 records, close to the plan's mix: about 35 direct, 7 hard and 8 the
      calendar cannot answer.
- [ ] Each record is marked `dev` (35) or `held_out` (15), with every type
      represented in both.
- [ ] The freeze is its own commit, with a message that says so.
- [ ] The test from issue #10 also checks the total, the split sizes, and that
      ids are unique.

---

### #12. Score retrieval and record the baseline

**Labels:** `week-2`, `eval`

Write `eval/run_eval.py` to score the system on the development set and
produce a row for `eval/results.md`. Answer accuracy and faithfulness are
graded by hand in week 4. This issue covers the automatic metrics only.

Depends on: #5, #11.

**Done when**

- [ ] Computes Recall@5 and MRR, matching on canonical URL and heading. The
      rule for matching `gold_heading` against a chunk's heading path is
      written down (for example, the last element of the path equals it).
- [ ] Computes correct refusals and false refusals by matching the fixed
      refusal sentence.
- [ ] Runs on the development set by default. The held-out set needs an
      explicit flag.
- [ ] Reports counts beside percentages, such as 28 of 35.
- [ ] Row 1 of `eval/results.md` holds the baseline (week 2 finish line).
- [ ] Tests check Recall@5 and MRR against a small example worked by hand.
