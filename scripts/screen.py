"""Code screen before any model call: drop document types that never change a preparer's work.

    python scripts/screen.py        # data/docs.json -> data/screened.json

Only Federal Register housekeeping is screened out (paperwork-burden comment requests, meeting
notices). Everything else goes to the model, which can still call it not relevant.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RULES = [
    ("paperwork comment request", re.compile(r"proposed collection|comment request|information collection|paperwork reduction act", re.I), ("title", "action")),
    ("meeting notice", re.compile(r"\bmeeting\b|advisory (committee|council)|taxpayer advocacy panel", re.I), ("title",)),
    ("staffing notice", re.compile(r"performance review board", re.I), ("title",)),
]


def screen(d):
    if d["source"] != "federal_register":
        return "to_model", ""
    for name, rx, fields in RULES:
        if any(rx.search(d.get(f) or "") for f in fields):
            return "screened_out", name
    return "to_model", ""


def main():
    docs = json.loads((ROOT / "data/docs.json").read_text())
    for d in docs:
        d["screen"], d["screen_reason"] = screen(d)
    (ROOT / "data/screened.json").write_text(json.dumps(docs, indent=1))
    n = sum(d["screen"] == "to_model" for d in docs)
    print(f"{len(docs)} documents, {len(docs) - n} screened out by code, {n} to the model")


if __name__ == "__main__":
    sys.exit(main())
