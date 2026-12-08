"""Code guards and the auto-apply policy, replayed day by day over the window.

    python scripts/decide.py             # every runs/map/run*.json -> runs/decide/run*.json
                                         # run1 is also applied: knowledge/current, ledger, review queue

For every operation Claude proposed, code checks:
  quote_found        the source quote appears word for word in the document (if not, the proposal is rejected)
  quote_long_enough  the quote is at least 12 characters, so a bare table cell cannot stand in for its row
  value_in_quote     the figure appears in that quote
  year_in_document   the year appears in the quote or elsewhere in the document
  not_prior_value    when the quote says the figure rose, the value is not the old figure
  key_on_file     add_year_value names a fact that exists, for a year not on file yet
  step_ok         the new figure is within 25% of the latest year on file
Only add_year_value on a fact marked auto, with every check passing, goes in on its own. Everything
else waits in the review queue. Documents are replayed in date order, so a figure that an earlier
document already added is recorded as already current, and a different figure for a year that is
now on file goes to review as a change.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from watcher import config as C, kb as K  # noqa: E402

OUT = ROOT / "runs/decide"


def norm(s):
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def num_forms(v):
    v = float(v)
    out = set()
    if v == int(v):
        i = int(v)
        out |= {f"{i:,}", str(i)}
        if i % 1_000_000 == 0:
            out.add(f"{i // 1_000_000} million")
    else:
        out |= {f"{v:,.2f}", f"{v:.2f}", f"{v}", f"{v:,}"}
        if v < 1:
            out.add(f"{round(v * 100, 1):g} cents")
    return out


def checks(op, doc, kb):
    q = norm(op["source_quote"])
    text = norm(doc["text"])
    c = {"quote_found": bool(q) and q in text, "quote_long_enough": len(q) >= 12}
    if op["op"] in ("add_year_value", "change_existing_value", "add_fact"):
        qq = op["source_quote"].replace(" ", " ")
        c["value_in_quote"] = any(re.search(r"(?<![\d.,])" + re.escape(f) + r"(?!\d|,\d|\.\d)", qq) for f in num_forms(op["value"]))
        y = str(op["tax_year"])
        c["year_in_document"] = y in op["source_quote"] or y in doc["text"]
    if op["op"] == "add_year_value":
        f = K.fact(kb, op["workflow"], op["key"])
        c["key_on_file"] = f is not None and op["tax_year"] not in {int(k) for k in f.get("values", {})}
        _, last = K.latest(f)
        c["step_ok"] = bool(last) and abs(op["value"] - last) / last <= C.AUTO_MAX_STEP
        # a quote that says the figure rose names the old figure too; entering the old one must not pass
        rose = re.search(r"increas|up from|rises|rose", op["source_quote"], re.I)
        c["not_prior_value"] = not (last is not None and float(op["value"]) == float(last) and rose)
    return c


def decide_doc(doc, res, kb):
    """Returns the decisions for one document's operations against the knowledge base as it stands."""
    out = []
    for op in res.get("operations", []):
        f = K.fact(kb, op["workflow"], op["key"]) if op["op"] in ("add_year_value", "change_existing_value") else None
        on_file = f and op["tax_year"] in {int(k) for k in f.get("values", {})}
        if op["op"] == "add_year_value" and on_file:
            have = f["values"][op["tax_year"]]["value"]
            if float(have) == float(op["value"]):
                out.append({**op, "decision": "already_current", "checks": {}, "reasons": ["same figure already on file"]})
                continue
            op = {**op, "op": "change_existing_value"}
        c = checks(op, doc, kb)
        failed = [k for k, v in c.items() if not v]
        if not c["quote_found"]:
            decision = "rejected"
        elif op["op"] in C.AUTO_OPS and not failed and f is not None and f.get("auto"):
            decision = "auto"
        else:
            decision = "review"
        reasons = failed[:] if decision != "auto" else []
        if decision == "review" and op["op"] not in C.AUTO_OPS:
            reasons.insert(0, f"{op['op']} always goes to a person")
        out.append({**op, "decision": decision, "checks": c, "reasons": reasons})
    return out


def replay(docs, results):
    kb = K.load()
    rows, ledger = [], []
    for d in docs:
        res = results.get(d["id"]) or {}
        if "error" in res or not res:
            rows.append({"id": d["id"], "date": d["date"], "relevance": "error", "workflows": [], "summary": "",
                         "ops": []})
            continue
        ops = decide_doc(d, res, kb)
        for o in ops:
            if o["decision"] == "auto":
                f = K.fact(kb, o["workflow"], o["key"])
                f.setdefault("values", {})[o["tax_year"]] = {"value": int(o["value"]) if float(o["value"]).is_integer() else o["value"],
                                                            "source": o["source_cite"], "added": d["date"]}
                cid = f"CHG-{len(ledger) + 1:04d}"
                o["change_id"] = cid
                ledger.append({"id": cid, "date": d["date"], "doc": d["id"], "doc_url": d["url"],
                               "workflow": o["workflow"], "key": o["key"], "tax_year": o["tax_year"],
                               "value": o["value"], "source_cite": o["source_cite"],
                               "source_quote": o["source_quote"], "status": "applied"})
        rows.append({"id": d["id"], "date": d["date"], "relevance": res["relevance"], "workflows": res["workflows"],
                     "summary": res["summary"], "ops": ops})
    return rows, ledger, kb


def review_md(rows, docs):
    by = {d["id"]: d for d in docs}
    lines = ["# Review queue", "", "Changes that wait for a person. Each one quotes its source.", ""]
    for r in rows:
        for o in r["ops"]:
            if o["decision"] not in ("review", "rejected"):
                continue
            d = by[r["id"]]
            what = (f"{o['key']} {o['tax_year']}: {o['value']:,}" if o["op"] != "rule_change"
                    else f"rule {o['key']}: {o['rule_text']}")
            lines += [f"## {r['date']} {d['number']} ({o['workflow']})", "",
                      f"- Proposed: {o['op']}, {what}",
                      f"- Why it waits: {'; '.join(o['reasons'])}",
                      f"- Source: {o['source_cite']} ({d['url']})",
                      f"- Quote: \"{o['source_quote']}\"", ""]
    return "\n".join(lines)


def main():
    docs = [d for d in json.loads((ROOT / "data/screened.json").read_text()) if d["screen"] == "to_model"]
    OUT.mkdir(parents=True, exist_ok=True)
    runs = sorted((ROOT / "runs/map").glob("run*.json"))
    for p in runs:
        results = json.loads(p.read_text())["results"]
        rows, ledger, kb = replay(docs, results)
        (OUT / p.name).write_text(json.dumps({"rows": rows, "ledger": ledger}, indent=1))
        n = {k: sum(o["decision"] == k for r in rows for o in r["ops"]) for k in ("auto", "review", "rejected", "already_current")}
        print(f"{p.name}: {n}")
        if p.name == "run1.json":
            K.save(kb)
            (ROOT / "ledger").mkdir(exist_ok=True)
            (ROOT / "ledger/changes.jsonl").write_text("".join(json.dumps(x) + "\n" for x in ledger))
            (ROOT / "review").mkdir(exist_ok=True)
            (ROOT / "review/queue.md").write_text(review_md(rows, docs))


if __name__ == "__main__":
    main()
