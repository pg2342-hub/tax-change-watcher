"""The guards and the auto-apply policy on small fixed cases, no network, no model."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import decide  # noqa: E402
import rollback  # noqa: E402
from watcher import kb as K  # noqa: E402

DOC = {"id": "irb:Rev. Proc. 2099-1", "date": "2026-10-20", "url": "https://example.gov/rp",
       "number": "Rev. Proc. 2099-1",
       "text": "SECTION 3. 2027 ADJUSTED ITEMS\n.14 Standard Deduction. For taxable years beginning in 2027, "
               "the standard deduction amounts are: Single $16,550\nMarried Individuals Filing Joint Returns $33,100\n"
               "The annual exclusion for gifts is $19,000 for 2027."}


def op(**kw):
    base = {"op": "add_year_value", "workflow": "individual-1040", "key": "std_deduction_single", "label": "",
            "tax_year": 2027, "value": 16550, "rule_text": "", "source_cite": "Rev. Proc. 2099-1 sec. 3.14",
            "source_quote": "Single $16,550", "why": ""}
    base.update(kw)
    return base


def run(*ops):
    return decide.decide_doc(DOC, {"operations": list(ops)}, K.load())


def test_routine_new_year_figure_goes_in():
    assert run(op())[0]["decision"] == "auto"


def test_quote_not_in_document_is_rejected():
    assert run(op(source_quote="Single $16,600"))[0]["decision"] == "rejected"


def test_value_must_be_in_the_quote():
    d = run(op(value=16600))[0]
    assert d["decision"] == "review" and "value_in_quote" in d["reasons"]


def test_digit_suffix_does_not_count():
    assert run(op(value=6550))[0]["decision"] == "review"


def test_big_jump_waits_for_a_person():
    d = run(op(key="std_deduction_mfj", value=33100, source_quote="Married Individuals Filing Joint Returns $33,100"))[0]
    assert d["decision"] == "auto"
    d = run(op(key="eitc_max_3plus"))[0]
    assert d["decision"] == "review" and "step_ok" in d["reasons"]


def test_same_figure_on_file_is_current_and_a_different_one_waits():
    kb = K.load()
    d = decide.decide_doc(DOC, {"operations": [op(key="annual_gift_exclusion", workflow="estates-gifts", tax_year=2026,
                                                     value=19000, source_quote="The annual exclusion for gifts is $19,000 for 2027.")]}, kb)[0]
    assert d["decision"] == "already_current"
    d = decide.decide_doc(DOC, {"operations": [op(tax_year=2026)]}, kb)[0]
    assert d["op"] == "change_existing_value" and d["decision"] == "review"


def test_rules_and_new_facts_always_wait():
    assert run(op(op="rule_change", value=0, tax_year=0, rule_text="x"))[0]["decision"] == "review"
    assert run(op(op="add_fact", key="new_thing"))[0]["decision"] == "review"


def test_replay_applies_once_then_rollback(tmp_path):
    later = dict(DOC, id="news:IR-2099-1", date="2026-10-21")
    res = {"relevance": "changes_knowledge", "workflows": ["individual-1040"], "summary": "", "operations": [op()]}
    rows, ledger, kb = decide.replay([DOC, later], {DOC["id"]: res, later["id"]: res})
    assert [o["decision"] for r in rows for o in r["ops"]] == ["auto", "already_current"]
    assert len(ledger) == 1 and K.fact(kb, "individual-1040", "std_deduction_single")["values"][2027]["value"] == 16550
    K.save(kb, tmp_path)
    lp = tmp_path / "ledger.jsonl"
    lp.write_text(json.dumps(ledger[0]) + "\n")
    rollback.rollback("CHG-0001", "test", folder=tmp_path, ledger_path=lp)
    assert 2027 not in K.fact(K.load(tmp_path), "individual-1040", "std_deduction_single")["values"]
    assert json.loads(lp.read_text())["status"] == "rolled_back"


def test_value_followed_by_comma_in_sentence():
    import scripts.decide as D
    op = {"op": "change_existing_value", "source_quote": "the limit is $18,250, up from $17,670 for 2026.",
          "value": 18250, "tax_year": 2027, "workflow": "individual-1040", "key": "adoption_credit_max"}
    doc = {"text": "In 2027 the limit is $18,250, up from $17,670 for 2026."}
    c = D.checks(op, doc, {})
    assert c["value_in_quote"] and c["quote_found"]


def test_bare_table_cell_is_not_a_quote():
    import scripts.decide as D
    op = {"op": "change_existing_value", "source_quote": "$360", "value": 360, "tax_year": 2028,
          "workflow": "information-returns", "key": "penalty_6721_per_return"}
    c = D.checks(op, {"text": "General Rule $360 $4,327,500 filed in 2028"}, {})
    assert c["quote_found"] and not c["quote_long_enough"]


def test_old_figure_from_an_increase_sentence_does_not_pass():
    kb = K.load()
    op = {"op": "add_year_value", "source_quote": "The limit is increased from $160,000 to $170,000 for 2027.",
          "value": 160000, "tax_year": 2027, "workflow": "retirement-plans", "key": "hce_414q"}
    c = decide.checks(op, {"text": op["source_quote"]}, kb)
    assert not c["not_prior_value"]
    op["value"] = 170000
    assert decide.checks(op, {"text": op["source_quote"]}, kb)["not_prior_value"]
