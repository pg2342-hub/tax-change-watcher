"""Undo one auto-applied change: the figure comes out of the knowledge base and the ledger says why.

    python scripts/rollback.py CHG-0007 --reason "IRS corrected the figure in a later notice"
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from watcher import kb as K  # noqa: E402

LEDGER = ROOT / "ledger/changes.jsonl"


def rollback(change_id, reason, folder=K.CURRENT, ledger_path=LEDGER):
    rows = [json.loads(x) for x in Path(ledger_path).read_text().splitlines() if x.strip()]
    row = next((r for r in rows if r["id"] == change_id), None)
    if row is None:
        raise SystemExit(f"{change_id}: not in the ledger")
    if row["status"] != "applied":
        raise SystemExit(f"{change_id}: already {row['status']}")
    kb = K.load(folder)
    f = K.fact(kb, row["workflow"], row["key"])
    vals = f.get("values", {})
    cur = vals.get(row["tax_year"]) or vals.get(str(row["tax_year"]))
    if not cur or float(cur["value"]) != float(row["value"]):
        raise SystemExit(f"{change_id}: the knowledge base no longer holds this figure; nothing to undo")
    vals.pop(row["tax_year"], None)
    vals.pop(str(row["tax_year"]), None)
    K.save(kb, folder)
    row.update(status="rolled_back", rolled_back_on=str(date.today()), reason=reason)
    Path(ledger_path).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return row


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("change_id")
    ap.add_argument("--reason", required=True)
    a = ap.parse_args()
    r = rollback(a.change_id, a.reason)
    print(f"{r['id']} rolled back: {r['workflow']} {r['key']} {r['tax_year']} = {r['value']}")
