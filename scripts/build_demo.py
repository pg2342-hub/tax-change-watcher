"""Build docs/index.html from the recorded runs (the page renders in the browser from embedded data).

    python scripts/build_demo.py
"""
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from watcher import config as C  # noqa: E402
from watcher import kb as K  # noqa: E402

REPO = "tax-change-watcher"
WHY = {"quote_found": "the quote is not in the document word for word",
       "quote_long_enough": "the quote is a bare table cell, too short to tie the figure to its row",
       "value_in_quote": "the figure is not in the quote",
       "year_in_document": "the year is not in the document",
       "not_prior_value": "the value is the old figure from a sentence that says it rose",
       "key_on_file": "that year is already on file",
       "step_ok": "the figure moved more than 25% from the latest year"}


def day(s):
    d = date.fromisoformat(s)
    return f"{d:%b} {d.day}"


def clean(s):
    s = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1 to \2", s or "")
    return re.sub(r"\s*[–—]\s*", ", ", s)


def outcome(row):
    ds = [o["decision"] for o in row["ops"]]
    if "auto" in ds:
        return "auto"
    if "review" in ds or "rejected" in ds:
        return "review"
    if "already_current" in ds:
        return "current"
    return "relevant" if row["relevance"] in ("relevant_no_change", "changes_knowledge") else "none"


def main():
    R = json.loads((ROOT / "runs/results.json").read_text())
    runs = R["runs"]
    if not runs:
        sys.exit("no runs scored yet")
    names = sorted(runs)
    # headline run: the weakest (fewest figures entered, then most critical)
    hname = min(names, key=lambda k: (runs[k]["figures_entered"], -len(runs[k]["critical"])))
    dec = json.loads((ROOT / f"runs/decide/{hname}.json").read_text())
    rows, ledger = dec["rows"], dec["ledger"]
    alldocs = json.loads((ROOT / "data/screened.json").read_text())
    by = {d["id"]: d for d in alldocs}
    seed = K.load()

    # knowledge before and after, per workflow
    applied = {(c["workflow"], c["key"], int(c["tax_year"])): c for c in ledger}
    pending = {}
    for r in rows:
        for o in r["ops"]:
            if o["decision"] in ("review", "rejected"):
                pending.setdefault(o["workflow"], []).append({
                    "doc": by[r["id"]]["number"] or r["id"], "url": by[r["id"]]["url"], "date": day(r["date"]),
                    "op": o["op"], "key": o["key"], "year": o["tax_year"], "value": o["value"],
                    "decision": o["decision"], "change": clean(o.get("change", "") or o.get("why", "")),
                    "quote": clean(o["source_quote"]),
                    "reasons": [WHY.get(x, x) for x in o.get("reasons", [])]})
    wf = []
    for w, k in seed.items():
        facts = []
        for f in k["facts"]:
            vals = {int(y): v["value"] for y, v in f["values"].items()}
            new = {y: c for (ww, kk, y), c in applied.items() if ww == w and kk == f["key"]}
            facts.append({"key": f["key"], "label": f["label"], "unit": f.get("unit", "USD"), "before": vals,
                          "added": {str(y): {"value": c["value"], "id": c["id"], "cite": c["source_cite"],
                                             "quote": clean(c["source_quote"]), "url": c["doc_url"], "date": day(c["date"])}
                                    for y, c in new.items()}})
        wf.append({"id": w, "title": k["title"], "facts": facts, "rules": len(k.get("rules", [])),
                   "pending": pending.get(w, [])})

    # timeline: every fetched document
    out_of = {r["id"]: r for r in rows}
    tl = []
    for d in alldocs:
        r = out_of.get(d["id"])
        tl.append({"d": d["date"], "o": "screened" if d["screen"] != "to_model" else (outcome(r) if r else "none"),
                   "n": d["number"] or d["title"][:60], "t": clean(d["title"][:110]), "s": d["source"], "u": d["url"],
                   "sum": clean(r["summary"]) if r else clean(d.get("screen_reason", ""))})

    gate = []
    for k in names:
        r = runs[k]
        gate.append({"run": k, "figs": r["figures"], "entered": r["figures_entered"], "review": r["figures_in_review"],
                     "missed": r["figures_missed"], "critical": len(r["critical"]), "missed_docs": len(r["missed_change_docs"]),
                     "rel": r["relevance_ok"], "labeled": r["labeled_docs"], "pass": r["gate_pass"]})
    fig_order = list(runs[names[0]]["figures"])
    labels = json.loads((ROOT / "labels/labels.json").read_text())
    same = 0
    for lab in labels.values():
        for f in lab["figures"]:
            fact = K.fact(seed, f["workflow"], f["key"])
            if fact and float(K.latest(fact)[1]) == float(f["value"]):
                same += 1
    strict = runs[hname].get("strict_change_docs", 0)
    tie = len({(runs[k]["figures_entered"], len(runs[k]["critical"])) for k in names}) == 1
    nd = {"fetched": len(alldocs), "screened": sum(d["screen"] != "to_model" for d in alldocs), "model": len(rows),
          "touched": sum(r["relevance"] in ("relevant_no_change", "changes_knowledge") for r in rows),
          "proposed": sum(1 for r in rows if any(o["decision"] != "already_current" for o in r["ops"])),
          "auto": sum(o["decision"] == "auto" for r in rows for o in r["ops"]),
          "review": sum(o["decision"] == "review" for r in rows for o in r["ops"]),
          "rejected": sum(o["decision"] == "rejected" for r in rows for o in r["ops"]),
          "current": sum(o["decision"] == "already_current" for r in rows for o in r["ops"])}
    src = {}
    for d in alldocs:
        src[d["source"]] = src.get(d["source"], 0) + 1
    cost = sum(json.loads(p.read_text()).get("cost_usd", 0) for p in sorted((ROOT / "runs/map").glob("run*.json")))
    min_e = min(g["entered"] for g in gate)
    n_fig = len(fig_order)
    max_c = max(g["critical"] for g in gate)
    all_pass = all(g["pass"] for g in gate)
    data = {"wf": wf, "tl": tl, "gate": gate, "fig_order": fig_order, "nd": nd, "start": C.START, "end": C.END,
            "headline": hname, "tie": tie, "strict": strict}
    lead = ("It reads what the IRS and Treasury publish, decides which accounting workflows a document touches, "
            "and drafts the update to that workflow's knowledge file with the source quoted. A new year's figure that passes "
            "every check goes in on its own and can be undone in one step; everything else waits for a person. Here it replays thirteen weeks of real guidance, one day at a time.")
    desc = (f"A watcher for IRS and Treasury guidance on three months of real documents: {min_e} of {n_fig} new figures "
            f"entered on their own in the weakest of {len(gate)} runs, {max_c} wrong figures entered.")
    subs = {"__DESC__": desc, "__LEAD__": lead, "__DATA__": json.dumps(data).replace("</", "<\\/"),
            "__NFETCH__": str(nd["fetched"]), "__NSCREEN__": str(nd["screened"]), "__NMODEL__": str(nd["model"]),
            "__NIRB__": str(src.get("irb", 0)), "__NFR__": str(src.get("federal_register", 0)), "__NNEWS__": str(src.get("irs_news", 0)),
            "__START__": f"{date.fromisoformat(C.START):%B} {date.fromisoformat(C.START).day}",
            "__END__": f"{date.fromisoformat(C.END):%B} {date.fromisoformat(C.END).day}, {date.fromisoformat(C.END).year}",
            "__NRUNS__": f"{len(gate)} full run" + ("s" if len(gate) != 1 else ""), "__COST__": f"${cost:.2f}", "__MODEL__": C.MODEL, "__REPO__": REPO,
            "__MINE__": str(min_e), "__NFIG__": str(n_fig), "__MAXC__": str(max_c),
            "__NSAME__": str(same), "__NSTRICT__": str(strict), "__BADGE__": "GO" if all_pass else "NO-GO", "__BADGECLS__": "go" if all_pass else "nogo"}
    html = TEMPLATE
    for k, v in subs.items():
        html = html.replace(k, v)
    assert not re.search("[–—]", re.sub(r"<script.*?</script>", "", html, flags=re.S)), "dash in visible text"
    out = ROOT / "docs/index.html"
    out.write_text(html)
    subprocess.run([sys.executable, str(ROOT / "scripts/demo_chrome.py"), str(out), "--repo", REPO], check=True)
    print(f"wrote {out} (headline {hname}: {runs[hname]['figures_entered']}/{n_fig})")


TEMPLATE = (ROOT / "docs/template.html").read_text() if (ROOT / "docs/template.html").exists() else ""

if __name__ == "__main__":
    main()
