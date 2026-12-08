"""The knowledge base: one YAML file per accounting workflow, facts by tax year plus plain rules."""
import copy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "knowledge/seed"
CURRENT = ROOT / "knowledge/current"


def load(folder=SEED):
    return {d["workflow"]: d for d in (yaml.safe_load(p.read_text()) for p in sorted(Path(folder).glob("*.yml")))}


def save(kb, folder=CURRENT):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for wf, d in kb.items():
        (folder / f"{wf}.yml").write_text(yaml.safe_dump(d, sort_keys=False, allow_unicode=True, width=110))


def fact(kb, wf, key):
    for f in kb.get(wf, {}).get("facts", []):
        if f["key"] == key:
            return f
    return None


def latest(f):
    if not f or not f.get("values"):
        return None, None
    y = max(int(k) for k in f["values"])
    return y, f["values"][y]["value"] if y in f["values"] else f["values"][str(y)]["value"]


def clone(kb):
    return copy.deepcopy(kb)


def render(kb):
    """The knowledge base as the model sees it: every workflow, fact key, year and value, and rule."""
    out = []
    for wf, d in kb.items():
        out.append(f"## {wf}: {d['title']}")
        for f in d.get("facts", []):
            vals = "; ".join(f"{y}: {v['value']:,} ({v['source']})" for y, v in sorted(f.get("values", {}).items()))
            note = f" Note: {f['note']}" if f.get("note") else ""
            out.append(f"- fact `{f['key']}` ({f['unit']}): {f['label']}. On file: {vals or 'none'}.{note}")
        for r in d.get("rules", []):
            out.append(f"- rule `{r['key']}`: {r['text']}")
        out.append("")
    return "\n".join(out)
