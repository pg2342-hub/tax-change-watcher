"""Every assumption in one place."""

# The 90 days the build replays: every source is read for items published in this window.
START = "2026-09-09"
END = "2026-12-08"

UA = "tax-change-watcher/0.1 (+https://github.com/pg2342-hub/tax-change-watcher)"

# Sources (all public, no key).
FR_API = "https://www.federalregister.gov/api/v1/documents.json"
FR_AGENCY = "internal-revenue-service"
IRB_INDEX = "https://www.irs.gov/irb"
IRS_NEWS_MONTHS = ["september-2026", "october-2026", "november-2026"]
IRS_NEWS_CURRENT = "https://www.irs.gov/newsroom/news-releases-for-current-month"
IRS_NEWS_MONTH_URL = "https://www.irs.gov/newsroom/news-releases-for-{month}"
NY_MEMO_PAGES = [
    "https://www.tax.ny.gov/pubs_and_bulls/memos/income_memos.htm",
    "https://www.tax.ny.gov/pubs_and_bulls/memos/sales_memos.htm",
    "https://www.tax.ny.gov/pubs_and_bulls/memos/withholding_memos.htm",
    "https://www.tax.ny.gov/pubs_and_bulls/memos/multitax_memos.htm",
]

MAX_DOC_CHARS = 120_000      # longer documents are cut (a few final regulations run past this)

MODEL = "claude-opus-5-5"
EFFORT = "low"

# Auto-apply policy (autonomy level: low-risk changes go in on their own, with a one-click rollback).
AUTO_OPS = {"add_year_value"}            # only a new tax year's value for an indexed figure
AUTO_MAX_STEP = 0.25                      # ...within 25% of the latest year on file
