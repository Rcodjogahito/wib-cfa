"""
Split words glued together at PDF extraction ("mostlikely", "thatinformation", "incomestatement")
in the classic bank and the 2027 universe (session 74).

Candidates were found with wordfreq (a rare token that splits into two common words) and every one
was read in context; legitimate compounds (nonsystematic, putable...), proper names, subscripts
(valuebeginning, betai) and LaTeX were left out. The list below is the reviewed result.
Whole-word, case-preserving replacement; fields containing LaTeX are skipped.

  python scripts/classic_fix/glued.py            (dry run)
  python scripts/classic_fix/glued.py --apply    (backup, write only if unchanged since the read,
        re-read, log to data/classic_fix/glued_applied.json)
"""
import argparse
import collections
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import OUT, sb_client  # noqa: E402
from topics import fetch  # noqa: E402

FIELDS = ["question_en", "option_a", "option_b", "option_c", "explanation_en"]
SPLIT = {
    "mostlikely": "most likely", "bestexecution": "best execution", "usingthe": "using the",
    "thatinformation": "that information", "standarddeviation": "standard deviation", "thebank": "the bank",
    "increasefinancial": "increase financial", "offersstronger": "offers stronger", "largenumber": "large number",
    "theirunique": "their unique", "thesupporting": "the supporting", "bydeveloping": "by developing",
    "ofwarranty": "of warranty", "estimatedreturns": "estimated returns", "weightsin": "weights in",
    "theunderlying": "the underlying", "paymentsis": "payments is", "ratioof": "ratio of", "checkon": "check on",
    "currencyper": "currency per", "samebut": "same but", "investedall": "invested all", "riskcan": "risk can",
    "remainunchanged": "remain unchanged", "placedin": "placed in", "financialstatements": "financial statements",
    "cashcharges": "cash charges", "interpretedcautiously": "interpreted cautiously",
    "likelyincludes": "likely includes", "expectedto": "expected to", "efficiencyof": "efficiency of",
    "hisemployer": "his employer", "receivedfrom": "received from", "herfinancially": "her financially",
    "helddecreases": "held decreases", "bringingit": "bringing it", "officeequipment": "office equipment",
    "incomestatement": "income statement", "unknownfuture": "unknown future",
    "capitalrequirements": "capital requirements", "policyis": "policy is", "returnsof": "returns of",
    "minusthe": "minus the", "theindividual": "the individual", "usuallyunaffected": "usually unaffected",
    "flowstatement": "flow statement", "workperformed": "work performed", "highproportion": "high proportion",
    "meanreturn": "mean return", "mostaccurately": "most accurately", "aninvestment": "an investment",
    "toprovide": "to provide", "theindustry": "the industry", "interestrate": "interest rate",
    "withrelevance": "with relevance", "offeredto": "offered to", "ratethe": "rate the",
    "risktolerance": "risk tolerance", "likelycorrect": "likely correct", "accountingprofit": "accounting profit",
    "manufacturingand": "manufacturing and", "financialreporting": "financial reporting",
    "mostaccurate": "most accurate", "ofsignificance": "of significance", "ofrejecting": "of rejecting",
    "toanother": "to another", "otherclient": "other client",
    "reconciliationrequirement": "reconciliation requirement", "couponrate": "coupon rate",
    "clientaccounts": "client accounts", "totheir": "to their", "underlyingdistribution": "underlying distribution",
    "differentcapital": "different capital", "andactively": "and actively", "offorward": "of forward",
    "premiumto": "premium to", "isrequired": "is required", "norequirements": "no requirements",
    "bydifferent": "by different", "analystgathered": "analyst gathered", "itcould": "it could",
    "reducedby": "reduced by", "bestdescribed": "best described", "thefundamental": "the fundamental",
    "anestimated": "an estimated", "bemeasured": "be measured", "overnightrate": "overnight rate",
    "therelative": "the relative", "tradebalance": "trade balance", "marketsentiment": "market sentiment",
    "thereturn": "the return", "ofcompliant": "of compliant", "shareownership": "share ownership",
    "riskis": "risk is", "allof": "all of", "iswhen": "is when", "formof": "form of", "atime": "a time",
}
LATEX = re.compile(r"\\(frac|text|times|left|right)|_\{")


def case_like(src, rep):
    return rep[0].upper() + rep[1:] if src[0].isupper() else rep


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    sb = sb_client()
    cols = "id,universe,item_type," + ",".join(FIELDS)
    rows = fetch(sb, "questions", cols, universe="classic") + fetch(sb, "questions", cols, universe="2027")
    rx = re.compile(r"(?<![A-Za-z0-9'’\-_{\\])(" + "|".join(sorted(SPLIT, key=len, reverse=True))
                    + r")(?![A-Za-z0-9'’\-_}])", re.I)
    plan, hits = {}, collections.Counter()
    for r in rows:
        upd = {}
        for k in FIELDS:
            v = r.get(k) or ""
            if LATEX.search(v):
                continue

            def rep(m):
                hits[m.group(1).lower()] += 1
                return case_like(m.group(1), SPLIT[m.group(1).lower()])
            nv = rx.sub(rep, v)
            if nv != v:
                upd[k] = nv
        if upd:
            plan[r["id"]] = (r, upd)
    print(f"{sum(hits.values())} splits in {len(plan)} rows "
          f"({collections.Counter((r['universe'], r.get('item_type')) for r, _ in plan.values())}); "
          f"unused: {sorted(set(SPLIT) - set(hits))}")
    if not a.apply:
        return
    stamp = datetime.datetime.now().isoformat()
    bk = os.path.join(OUT, "backup_glued.json")
    json.dump({qid: {k: r.get(k) for k in FIELDS} for qid, (r, _) in plan.items()},
              open(bk, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log_path = os.path.join(OUT, "glued_applied.json")
    log = json.load(open(log_path, encoding="utf-8")) if os.path.exists(log_path) else {}
    ok = fail = skip = 0
    for qid, (r, upd) in plan.items():
        cur = sb.table("questions").select(",".join(FIELDS)).eq("id", qid).execute().data[0]
        if any(cur.get(k) != r.get(k) for k in upd):
            skip += 1
            continue
        sb.table("questions").update(upd).eq("id", qid).execute()
        after = sb.table("questions").select(",".join(FIELDS)).eq("id", qid).execute().data[0]
        if all(after.get(k) == v for k, v in upd.items()):
            ok += 1
            log[qid] = {"at": stamp, "fields": sorted(upd)}
        else:
            fail += 1
            print("  FAIL", qid)
    json.dump(log, open(log_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"applied {ok}, skipped {skip}, failed {fail}; backup {bk}")


if __name__ == "__main__":
    main()
