# Tax Change Watcher

Accounting teams keep the figures and rules their work depends on (standard deductions, plan limits, penalty amounts, filing thresholds) in knowledge files that someone has to keep current by hand. This watcher reads what the IRS and Treasury publish, decides which workflows each document touches, and drafts the update to that workflow's knowledge file with the source quoted. A new year's figure that passes every check goes in on its own and can be undone in one step. Rule changes, new facts and anything that fails a check wait for a person.

Results: https://pranavgudise.dev/tax-change-watcher/

## What it reads

Three months of real documents, September 9 to December 8, 2026:

- every item in the Internal Revenue Bulletin (parsed from the bulletin HTML),
- every IRS document in the Federal Register (API),
- every IRS news release,
- New York tax bulletin pages (no new memos in the window).

## How it decides

1. `scripts/fetch.py` pulls the documents and drops the Federal Register copy when the same rule also appears in a bulletin.
2. `scripts/screen.py` screens out paperwork with code first: comment requests on forms, meeting notices, staffing notices.
3. `scripts/map.py` sends the rest to Claude (Message Batches API, knowledge files cached in the system prompt, JSON schema output). Each proposed change carries the sentence or table row it came from, copied exactly.
4. `scripts/decide.py` checks every proposal in code and replays the documents in date order:
   - the quote is in the document word for word (otherwise the proposal is rejected) and is long enough to tie the figure to its sentence or table row,
   - the figure is in the quote and the year is in the document,
   - when the quote says the figure rose, the value is not the old figure,
   - the fact exists and that year is not on file yet,
   - the figure moved no more than 25% from the latest year.
   Only a new year's figure on a fact marked `auto` with every check passing is applied. A later copy of the same figure is skipped as already current. A different figure for a year on file, a new fact or a rule change goes to `review/queue.md`.
5. Every applied change gets an ID in `ledger/changes.jsonl`. `python scripts/rollback.py CHG-0004 --reason "..."` restores the file and marks the entry rolled back.

Figures are stored by tax year and a new year is added next to the old one, because returns for a year are prepared during the following year.

## How it is graded

`labels/labels.json` (written by `scripts/make_labels.py`) holds a hand label for each of the 111 documents the model reads: which classes are acceptable, and every figure the window should add. `scripts/score.py` grades each run. The gate: no wrong figure entered on its own, no missed document that changes the knowledge, and at least 90% of the new figures entered on their own, in every one of three runs.

## Run it

```
pip install -r requirements.txt
python scripts/fetch.py
python scripts/screen.py
python scripts/map.py --runs 3
python scripts/decide.py
python scripts/score.py
python scripts/build_demo.py
```

The recorded runs were made in GitHub Actions (`.github/workflows/record.yml`).

## Data note

The documents are real. The six workflow knowledge files in `knowledge/seed` were written for this demo from the IRS's own 2026 figures (IR-2025-103, Rev. Proc. 2025-32, IR-2025-111, Notice 2025-67) and stand in for a firm's files.
