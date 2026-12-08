"""Claude reads each document that passed the screen and proposes the knowledge-base change.

    python scripts/map.py --runs 3        # runs/map/run1.json .. run3.json

One request per document through the Message Batches API. The knowledge base and the
instructions are one cached system prompt. A run whose prompt and inputs match what is on
disk is reused, never paid twice.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from watcher import config as C, kb as K, llm  # noqa: E402

OUT = ROOT / "runs/map"

INSTRUCTIONS = """You keep the knowledge base that an accounting firm's AI agents use to prepare returns and run payroll and plan work. Each day you read new federal and New York tax guidance and decide what, if anything, in the knowledge base has to change. A person reviews anything that is not a routine figure.

The knowledge base has one section per workflow. A fact holds a figure by tax year (or the year the note on that fact names). A rule is a short instruction in plain words. Returns for one tax year are prepared during the next year, so a new year's figure is ADDED next to the old year's; it never replaces it.

For the document you are given, answer:

relevance:
- changes_knowledge: something in the knowledge base must be added or changed because of this document.
- relevant_no_change: a preparer in one of these workflows would want to know about it, but nothing stored changes (for example a reminder, a filing-season announcement, an extension of a deadline that is already on file, a list of revoked charities, a draft form).
- not_relevant: nothing these workflows do depends on it (enforcement news, scams, agency operations, meetings, paperwork-burden comment requests, topics outside these workflows).

workflows: every workflow id that should hear about it (empty when not_relevant).

operations (empty unless changes_knowledge), each one of:
- add_year_value: a figure for a fact key that already exists, for a year that is not on file yet. Give the key, the year, and the value as a plain number.
- change_existing_value: a different figure for a fact key and a year that ARE already on file (a correction or a law change). Give the key, the year, and the new value.
- add_fact: a figure the knowledge base should hold but has no key for yet. Make a short snake_case key and give a label, the year and the value.
- rule_change: a stored rule is now wrong or incomplete, or a new rule is needed. Give the rule key (an existing one, or a new snake_case key), and the full replacement text in plain words.

Every operation must carry source_quote: one sentence or table row copied EXACTLY, character for character, from the document, that shows the figure or the change. Copy it; do not tidy, reword or join pieces. For a figure in a table, copy the whole row as it appears, starting at the row heading (for example "General Rule (§ 6721(a)(1)) $360 $4,327,500"); a bare cell such as "$360" proves nothing and is rejected. For a rule_change, value is 0 and tax_year is 0 unless the rule is tied to one year. Use source_cite for the document's own name and section (for example "Rev. Proc. 2026-35 sec. 3.12").

Only propose what the document itself says. A news release that repeats a notice is fine to use; a figure you know from elsewhere is not. If a figure in the document is for a year the knowledge base already holds with the same value, propose nothing for it. Use summary for one plain sentence a preparer would understand, and why (on each operation) for one sentence on what changes for the workflow.

Workflow ids: {wfs}

KNOWLEDGE BASE (as of the start of the window)
{kb}"""


def schema():
    op = {"type": "object", "additionalProperties": False,
          "required": ["op", "workflow", "key", "label", "tax_year", "value", "rule_text",
                       "source_cite", "source_quote", "why"],
          "properties": {"op": {"type": "string", "enum": ["add_year_value", "change_existing_value",
                                                           "add_fact", "rule_change"]},
                         "workflow": {"type": "string"}, "key": {"type": "string"},
                         "label": {"type": "string"}, "tax_year": {"type": "integer"},
                         "value": {"type": "number"}, "rule_text": {"type": "string"},
                         "source_cite": {"type": "string"}, "source_quote": {"type": "string"},
                         "why": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False,
            "required": ["relevance", "workflows", "summary", "operations"],
            "properties": {"relevance": {"type": "string", "enum": ["changes_knowledge", "relevant_no_change",
                                                                     "not_relevant"]},
                           "workflows": {"type": "array", "items": {"type": "string"}},
                           "summary": {"type": "string"},
                           "operations": {"type": "array", "items": op}}}


def system_prompt():
    kb = K.load()
    return INSTRUCTIONS.replace("{wfs}", ", ".join(kb)).replace("{kb}", K.render(kb))


def brief(d):
    head = [f"Source: {d['source']}", f"Document: {d['number']}", f"Title: {d['title']}",
            f"Published: {d['date']}", f"URL: {d['url']}"]
    if d.get("action"):
        head.append(f"Federal Register action: {d['action']}")
    cut = " (cut at this length)" if d["chars"] > len(d["text"]) else ""
    return "\n".join(head) + f"\n\nFULL TEXT{cut}:\n{d['text']}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", default="", help="comma-separated doc ids (fix loop)")
    args = ap.parse_args()
    docs = json.loads((ROOT / "data/screened.json").read_text())
    docs = [d for d in docs if d["screen"] == "to_model"]
    if args.only:
        keep = set(args.only.split(","))
        docs = [d for d in docs if d["id"] in keep]
    system = system_prompt()
    h = hashlib.sha256((system + json.dumps(schema()) + C.MODEL + C.EFFORT
                        + json.dumps([d["id"] + d["text"] for d in docs])).encode()).hexdigest()[:12]
    OUT.mkdir(parents=True, exist_ok=True)
    import anthropic
    client = anthropic.Anthropic()
    for k in range(1, args.runs + 1):
        path = OUT / (f"run{k}.json" if not args.only else f"fix{k}.json")
        if path.exists() and json.loads(path.read_text()).get("prompt") == h:
            print(f"map {path.name}: reusing (prompt {h})")
            continue
        items = [(d["id"].replace(":", "_").replace(" ", "_").replace(".", "")[:64],
                  llm.params(C.MODEL, C.EFFORT, system, schema(), brief(d), max_tokens=6000)) for d in docs]
        ids = {i: d["id"] for (i, _), d in zip(items, docs)}
        out, usage, cost = llm.run_batch(client, items)
        res = {ids[i]: v for i, v in out.items()}
        path.write_text(json.dumps({"prompt": h, "model": C.MODEL, "effort": C.EFFORT, "usage": usage,
                                    "cost_usd": cost, "results": res}, indent=1))
        print(f"map {path.name}: {len(res)} documents, ${cost:.2f}")


if __name__ == "__main__":
    main()
