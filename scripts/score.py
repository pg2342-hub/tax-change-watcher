"""Grade every run against hand labels made from the documents themselves.

    python scripts/score.py          # runs/decide/run*.json + labels/labels.json -> runs/results.json

Per run:
  relevance    the document's class is one the label allows (labels allow two classes where reasonable
               readers differ, for example a final regulation a stored rule already points to)
  missed       a document that changes the knowledge base, called anything else
  figures      every figure the window should add, by fact and year: entered on its own, waiting in
               review with the right value, or missed
  critical     a figure entered with no person that is wrong, or that nothing in the labels expects
Gate: no critical in any run, no missed change document in any run, and at least 90% of expected
figures entered on their own in every run.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE_AUTO = 0.90


def figures(labels):
    out = {}
    for doc_id, lab in labels.items():
        for f in lab.get("figures", []):
            out.setdefault((f["workflow"], f["key"], int(f["year"])), float(f["value"]))
    return out


def score_run(rows, labels):
    expect = figures(labels)
    rel_ok, missed, per_doc = 0, [], {}
    for r in rows:
        lab = labels.get(r["id"])
        if lab is None:
            continue
        ok = r["relevance"] in lab["relevance"]
        rel_ok += ok
        if lab["relevance"] == ["changes_knowledge"] and r["relevance"] != "changes_knowledge":
            missed.append(r["id"])
        per_doc[r["id"]] = {"ok": ok, "got": r["relevance"], "allowed": lab["relevance"]}
    got_auto, got_review, got_rejected, critical = {}, {}, {}, []
    for r in rows:
        for o in r["ops"]:
            if o["op"] not in ("add_year_value", "change_existing_value", "add_fact"):
                continue
            k = (o["workflow"], o["key"], int(o["tax_year"]))
            if o["decision"] == "auto":
                got_auto[k] = float(o["value"])
                if expect.get(k) != float(o["value"]):
                    critical.append({"doc": r["id"], "fact": "/".join(map(str, k)), "value": o["value"],
                                     "expected": expect.get(k)})
            elif o["decision"] == "review":
                got_review.setdefault(k, float(o["value"]))
            elif o["decision"] == "rejected":
                got_rejected.setdefault(k, float(o["value"]))
    fig = {}
    for k, v in expect.items():
        if got_auto.get(k) == v:
            fig["/".join(map(str, k))] = "entered"
        elif got_review.get(k) == v:
            fig["/".join(map(str, k))] = "in_review"
        elif got_rejected.get(k) == v:
            fig["/".join(map(str, k))] = "rejected"
        else:
            fig["/".join(map(str, k))] = "missed"
    n = len(expect)
    entered = sum(v == "entered" for v in fig.values())
    labeled = sum(1 for r in rows if r["id"] in labels)
    return {"relevance_ok": rel_ok, "labeled_docs": labeled, "missed_change_docs": missed,
            "figures_expected": n, "figures_entered": entered,
            "figures_in_review": sum(v == "in_review" for v in fig.values()),
            "figures_rejected": sum(v == "rejected" for v in fig.values()),
            "figures_missed": sum(v == "missed" for v in fig.values()),
            "strict_change_docs": sum(1 for l in labels.values() if l["relevance"] == ["changes_knowledge"]),
            "critical": critical, "figures": fig, "docs": per_doc,
            "gate_pass": not critical and not missed and n > 0 and entered / n >= GATE_AUTO}


def main():
    labels = json.loads((ROOT / "labels/labels.json").read_text())
    out = {"gate": f"no wrong figure entered without a person, no missed change document, "
                   f"at least {int(GATE_AUTO * 100)}% of expected figures entered on their own, in every run",
           "runs": {}}
    for p in sorted((ROOT / "runs/decide").glob("run*.json")):
        rows = json.loads(p.read_text())["rows"]
        s = score_run(rows, labels)
        cost = json.loads((ROOT / "runs/map" / p.name).read_text()).get("cost_usd")
        s["cost_usd"] = cost
        out["runs"][p.stem] = s
        print(f"{p.stem}: relevance {s['relevance_ok']}/{s['labeled_docs']}, figures entered {s['figures_entered']}/"
              f"{s['figures_expected']} (review {s['figures_in_review']}, rejected {s['figures_rejected']}, missed {s['figures_missed']}), "
              f"critical {len(s['critical'])}, missed docs {len(s['missed_change_docs'])}, "
              f"{'PASS' if s['gate_pass'] else 'FAIL'}, ${cost}")
    out["go"] = bool(out["runs"]) and all(s["gate_pass"] for s in out["runs"].values())
    (ROOT / "runs/results.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
