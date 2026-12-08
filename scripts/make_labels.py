"""Hand labels, written from reading each document (kept as code so every call is visible).

    python scripts/make_labels.py    # -> labels/labels.json
"""
import json
d=[x for x in json.load(open('data/screened.json')) if x['screen']=='to_model']
NR=["not_relevant"]; NRR=["not_relevant","relevant_no_change"]; RN=["relevant_no_change","not_relevant"]
RC=["relevant_no_change","changes_knowledge"]; ANY=["relevant_no_change","changes_knowledge","not_relevant"]
CH=["changes_knowledge"]
lab={}
def F(w,k,y,v): return {"workflow":w,"key":k,"year":y,"value":v}
I,R,P,E,B,IR="individual-1040","retirement-plans","payroll-benefits","estates-gifts","business-depreciation","information-returns"
special={
 "news:IR-2026-133":(CH,[F(I,"std_deduction_single",2027,16600),F(I,"std_deduction_mfj",2027,33200),F(I,"std_deduction_hoh",2027,24925),
   F(I,"bracket_37_single",2027,661375),F(I,"bracket_37_mfj",2027,793650),F(I,"amt_exemption_single",2027,93000),F(I,"amt_exemption_mfj",2027,144700),
   F(I,"eitc_max_3plus",2027,8496),F(I,"foreign_earned_income_exclusion",2027,137300),F(I,"adoption_credit_max",2027,18250),
   F(E,"basic_exclusion_amount",2027,15480000),F(E,"annual_gift_exclusion",2027,20000),F(E,"noncitizen_spouse_gift_exclusion",2027,201000),
   F(B,"sec179_limit",2027,2640000),F(B,"sec179_suv_cap",2027,33100),
   F(P,"transit_parking_monthly",2027,350),F(P,"health_fsa_limit",2027,3500),F(P,"health_fsa_carryover",2027,700)]),
 "news:IR-2026-136":(CH,[F(R,"deferral_402g",2027,25500),F(R,"catchup_50",2027,8500),F(R,"catchup_60_63",2027,11750),F(R,"ira_limit",2027,7500),
   F(R,"ira_catchup",2027,1100),F(R,"simple_deferral",2027,17500),F(R,"simple_catchup",2027,4000)]),
 "irb:Notice 2026-66":(CH,[F(R,"db_limit_415b",2027,300000),F(R,"dc_limit_415c",2027,75000),F(R,"comp_limit_401a17",2027,375000),
   F(R,"hce_414q",2027,170000),F(R,"key_employee_416i",2027,245000),F(R,"roth_catchup_wage_threshold",2027,155000)]),
 "irb:Rev. Proc. 2026-35":(CH,[F(I,"kiddie_tax_unearned_threshold",2027,1400),F(IR,"nec_misc_threshold",2027,2100),F(B,"sec179_phaseout",2027,4230000),
   F(IR,"penalty_6721_per_return",2028,360),F(IR,"penalty_6721_max_large",2028,4327500),F(IR,"penalty_6721_max_small",2028,1442500)]),
 "irb:Notice 2026-69":(RC,[]),
}
rel={
 # rules the knowledge base keeps (charitable revocations, OBBBA deductions, 414A, Trump accounts touching payroll)
 "irb:Announcement 2026-16":RC,"irb:Announcement 2026-18":RC,"irb:Announcement 2026-19":RC,
 "irb:T.D. 10054":RC,"news:IR-2026-135":RC,"news:IR-2026-141":ANY,"fr:2026-23530":ANY,"fr:C1-2026-23530":ANY,
 "fr:2026-20021":ANY,"fr:2026-20027":ANY,"irb:T.D. 10056":ANY,"fr:2026-22506":ANY,
 # touches a workflow, no stored figure changes
 "irb:Rev. Proc. 2026-29":RN,"irb:Rev. Proc. 2026-31":RN,"irb:Rev. Proc. 2026-37":ANY,"irb:REG-116506-25":RN,
 "news:IR-2026-126":RN,"irb:Rev. Proc. 2026-33":RN,"irb:Rev. Proc. 2026-34":RN,"news:IR-2026-148":RN,"irb:Rev. Rul. 2026-22":RN,
 "irb:REG-107855-25":RN,"irb:Notice 2026-51":NRR,"irb:Notice 2026-57":NRR,"irb:Notice 2026-65":NRR,"irb:Notice 2026-70":NRR,
 "irb:Notice 2026-60":RN,"irb:Rev. Rul. 2026-18":RN,"fr:2026-20447":RN,"news:IR-2026-121":RN,"fr:2026-21056":RN,"fr:2026-23384":NRR,
 "irb:T.D. 10055":RN,"irb:T.D. 10057":RN,"irb:REG-117199-25":RN,"news:IR-2026-117":RN,"news:IR-2026-147":RN,"news:IR-2026-123":RN,
 "irb:REG-119882-25":RN,"news:IR-2026-115":NRR,"irb:REG-117095-25":NRR,"news:IR-2026-110":NRR,"irb:Notice 2026-54":NRR,
 "news:IR-2026-116":NRR,"irb:Notice 2026-63":NRR,"news:IR-2026-149":ANY,"news:IR-2026-140":NRR,"news:IR-2026-128":NRR,
 "irb:Rev. Rul. 2026-19":NRR,"irb:Rev. Rul. 2026-21":NRR,"irb:Rev. Rul. 2026-24":NRR,"irb:Rev. Rul. 2026-25":NRR,"news:IR-2026-144":NRR,
 "irb:Announcement 2026-22":NRR,"irb:Notice 2026-58":NRR,"irb:Rev. Proc. 2026-32":NRR,"irb:T.D. 10060":NRR,"news:IR-2026-109":NRR,
 "fr:2026-23514":NRR,"news:IR-2026-129":NRR,"news:IR-2026-134":NRR,"news:IR-2026-130":NRR,"news:IR-2026-125":NRR,"news:IR-2026-122":NRR,
 "irb:Notice 2026-52":NRR,"irb:REG-119986-25":NRR,
}
# documents that create a credit, fee, election or method change inside a workflow that has no entry for it:
# proposing a new rule (which always waits for a person) is as right as calling them relevant with no change
NEWRULE=["irb:T.D. 10055","irb:REG-117095-25","news:IR-2026-115","news:IR-2026-117","irb:T.D. 10057","irb:REG-117199-25",
 "news:IR-2026-123","news:IR-2026-147","news:IR-2026-148","irb:Rev. Proc. 2026-32"]
for k in NEWRULE: rel[k]=ANY
for x in d:
    k=x['id']
    if k in special: r,f=special[k]
    else: r,f=rel.get(k,NR),[]
    lab[k]={"title":x['title'][:120],"relevance":r,"figures":f}
json.dump(lab,open('labels/labels.json','w'),indent=1)
from collections import Counter
print(len(lab),Counter(tuple(v['relevance']) for v in lab.values()),sum(len(v['figures']) for v in lab.values()))
missing=[k for k in list(rel)+list(special) if k not in lab]; print('unknown ids',missing)
