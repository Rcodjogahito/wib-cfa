"""
Classic bank correction (session 71), step 3: validate and apply reviewed results.

Reads data/classic_fix/results/batch_*.json (reviewer proposals) and
data/classic_fix/review.json (decisions of the main session after reading each
proposal: {"<id>": {"action": "accept" | "reject" | "hide" | "patch", "patch": {...}, "note": "..."}}).
Only ids present in review.json are applied, so nothing goes live unread.

  fixed + accept     -> patch the fields (current value must equal the backup value)
  any   + patch      -> apply the main session's own patch instead
  unfixable + accept -> hide: universe 'classic' -> 'classic_hidden' (row kept, history kept)
  any   + hide       -> hide
  no_defect + accept -> nothing to change, recorded as checked
  reject             -> nothing

  python scripts/classic_fix/apply.py            (dry run: validation + plan)
  python scripts/classic_fix/apply.py --apply    (writes to Supabase, then re-reads every row)
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import OUT, sb_client  # noqa: E402

ALLOWED = {"question_en", "option_a", "option_b", "option_c", "correct_answer", "explanation_en", "topic"}
CLASSIC_TOPICS = {"Ethics & Professional Standards", "Quantitative Methods", "Economics",
                  "Financial Statement Analysis", "Corporate Issuers", "Equity Investments", "Fixed Income",
                  "Derivatives", "Alternative Investments", "Portfolio Management"}
HIDDEN = "classic_hidden"


def check_patch(qid, patch, row):
    errs = []
    for k, v in patch.items():
        if k == "explanation_fr":
            # only clearing is allowed: a French text translated from a replaced (wrong) explanation
            if v != "" or not patch.get("explanation_en"):
                errs.append("explanation_fr can only be cleared, with a new explanation_en")
            continue
        if k not in ALLOWED:
            errs.append(f"field {k} not allowed")
            continue
        if not isinstance(v, str) or not v.strip():
            errs.append(f"{k} empty")
            continue
        if k == "topic" and v not in CLASSIC_TOPICS:
            errs.append(f"topic {v!r} is not a classic topic")
        if k == "correct_answer" and v not in ("A", "B", "C"):
            errs.append(f"key {v!r}")
        if "—" in v:
            errs.append(f"{k}: long dash")
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", v):
            errs.append(f"{k}: control character")
        if re.search(r"\\(frac|sqrt|times|sigma|text|left|right)\b|\$\$|[⟦⟧⟪⟫⟬⟭]", v):
            errs.append(f"{k}: LaTeX or rich marker")
        if v == row.get(k):
            errs.append(f"{k}: unchanged")
    if "question_en" in patch and not patch["question_en"].split("\n", 1)[0].strip():
        errs.append("question_en: empty first line")
    return errs


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--prefix", default="batch",
                    help="second pass: results/<prefix>_*.json, review_<prefix>.json, backup_<prefix>.json, "
                         "applied_<prefix>.json")
    a = ap.parse_args()

    backup = {}
    second = a.prefix != "batch"
    for f in ([os.path.join(OUT, f"backup_{a.prefix}.json")] if second
              else [f for f in sorted(glob.glob(os.path.join(OUT, "backup_*.json")))
                    if os.path.basename(f)[7:8].isdigit()]):
        for k, v in json.load(open(f, encoding="utf-8")).items():
            backup.setdefault(k, v)  # the oldest backup = the original row
    results = {}
    for f in sorted(glob.glob(os.path.join(OUT, "results", f"{a.prefix}_*.json"))):
        for r in json.load(open(f, encoding="utf-8")):
            assert r["id"] not in results, f"duplicate result {r['id']}"
            r["_file"] = os.path.basename(f)
            results[r["id"]] = r
    rp = os.path.join(OUT, f"review_{a.prefix}.json" if second else "review.json")
    review = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}

    plan, errors = [], []
    for qid, dec in review.items():
        r = results.get(qid, {})
        row = backup[qid]
        act = dec["action"]
        if act == "reject" or (act == "accept" and r.get("verdict") == "no_defect"):
            continue
        if act == "hide" or (act == "accept" and r.get("verdict") == "unfixable"):
            plan.append((qid, "hide", None))
            continue
        patch = dec.get("patch") if act == "patch" else (r.get("patch") if r.get("verdict") == "fixed" else None)
        if not patch:
            errors.append((qid, f"action {act} without a patch"))
            continue
        e = check_patch(qid, patch, row)
        if e:
            errors.append((qid, e))
        else:
            plan.append((qid, "patch", patch))
    print(f"results {len(results)}, reviewed {len(review)}, plan: "
          f"{sum(p[1] == 'patch' for p in plan)} patches, {sum(p[1] == 'hide' for p in plan)} hides")
    for e in errors:
        print("  ERROR", e)
    if errors or not a.apply:
        return

    sb = sb_client()
    log_path = os.path.join(OUT, f"applied_{a.prefix}.json" if second else "applied.json")
    log = json.load(open(log_path, encoding="utf-8")) if os.path.exists(log_path) else {}
    for qid, kind, patch in plan:
        row = backup[qid]
        if qid in log:
            # a row already patched can still be hidden later (duplicate found across batches):
            # the expected current state is the backup plus the patch already applied
            if not (kind == "hide" and log[qid]["kind"] == "patch"):
                continue
            row = {**row, **log[qid]["update"]}
        cur = sb.table("questions").select("*").eq("id", qid).execute().data[0]
        drift = [k for k in ALLOWED | {"universe", "explanation_fr"} if cur.get(k) != row.get(k)]
        if drift:
            print("  SKIP (changed since backup)", qid, drift)
            continue
        upd = {"universe": HIDDEN} if kind == "hide" else patch
        sb.table("questions").update(upd).eq("id", qid).eq("universe", "classic").execute()
        after = sb.table("questions").select("*").eq("id", qid).execute().data[0]
        ok = all(after.get(k) == v for k, v in upd.items())
        print(("  OK  " if ok else "  FAIL"), kind, qid)
        if ok:
            if qid in log:  # patched earlier, hidden now: keep the patch on record
                log[qid] = {"kind": "patch+hide", "update": {**log[qid]["update"], **upd}}
            else:
                log[qid] = {"kind": kind, "update": upd}
            json.dump(log, open(log_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("applied total:", len(log))


if __name__ == "__main__":
    main()
