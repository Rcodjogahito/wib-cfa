"""
Restore words whose fi / fl / ff / ffi / ffl ligature was dropped at PDF extraction
("nancial" -> "financial", "xed" -> "fixed", "rms" -> "firms") in the classic bank and in
the classic copies of the 2027 universe (session 74). The app repairs some fl / ff / ffi
words at display time (src/styles.py, _LIGA_RULES), never the fi ones.

Candidates: every lower-case word w of the live bank that contains a ligature and whose
form without the ligature also occurs in the bank. Broken forms that are real words or
names are excluded by hand (EXCLUDE). Whole-word, case-preserving replacement.

  python scripts/classic_fix/ligatures.py            (dry run: counts and contexts)
  python scripts/classic_fix/ligatures.py --apply    (backup, write only if the row is
        unchanged since the read, re-read, log to data/classic_fix/ligatures_applied.json)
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
LIGS = ("ffi", "ffl", "ff", "fi", "fl")
# broken forms that are real words, names or too ambiguous to replace blindly
EXCLUDE = {"eur", "ips", "red", "led", "int", "oral", "owing", "nes", "ght", "ight", "arm", "ona", "eld",
           "ned", "atter", "toer", "ghts", "oat", "ling", "rene", "ows", "oor", "ned"}


def case_like(src, word):
    if src.isupper() and len(src) > 1:
        return word.upper()
    if src[0].isupper():
        return word[0].upper() + word[1:]
    return word


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--skip", help="json file of classic ids (and their 2027 copies) to leave out for now")
    a = ap.parse_args()
    sb = sb_client()
    cols = "id,universe,item_type,meta," + ",".join(FIELDS)
    rows = fetch(sb, "questions", cols, universe="classic") + \
        [r for r in fetch(sb, "questions", cols, universe="2027") if r.get("item_type") == "classic"]

    if a.skip:
        skip_ids = set(json.load(open(a.skip, encoding="utf-8")))
        rows = [r for r in rows if r["id"] not in skip_ids
                and (r.get("meta") or {}).get("classic_id") not in skip_ids]
    words = collections.Counter()
    for r in rows:
        for k in FIELDS:
            words.update(w.lower() for w in re.findall(r"[A-Za-z]+", r.get(k) or ""))
    mapping = {}
    for w in words:
        for lig in LIGS:
            if lig in w:
                b = w.replace(lig, "")
                if len(b) >= 3 and b in words and b != w and b not in EXCLUDE:
                    mapping.setdefault(b, w)
    if not mapping:
        print("no broken form left")
        return
    rx = re.compile(r"\b(" + "|".join(sorted(map(re.escape, mapping), key=len, reverse=True)) + r")\b", re.I)

    plan, hits = {}, collections.Counter()
    for r in rows:
        upd = {}
        for k in FIELDS:
            v = r.get(k) or ""

            def rep(m):
                hits[m.group(1).lower()] += 1
                return case_like(m.group(1), mapping[m.group(1).lower()])
            nv = rx.sub(rep, v)
            if nv != v:
                upd[k] = nv
        if upd:
            plan[r["id"]] = (r, upd)
    print(f"{len(mapping)} broken forms, {sum(hits.values())} replacements in {len(plan)} rows "
          f"({collections.Counter(r['universe'] for r, _ in plan.values())})")
    for b, n in hits.most_common():
        print(f"  {b} -> {mapping[b]}: {n}")
    if not a.apply:
        return

    stamp = datetime.datetime.now().isoformat()
    bk = os.path.join(OUT, "backup_ligatures.json")
    json.dump({qid: {k: r.get(k) for k in FIELDS} for qid, (r, _) in plan.items()},
              open(bk, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log_path = os.path.join(OUT, "ligatures_applied.json")
    log = json.load(open(log_path, encoding="utf-8")) if os.path.exists(log_path) else {}
    ok = fail = skip = 0
    for qid, (r, upd) in plan.items():
        cur = sb.table("questions").select(",".join(FIELDS)).eq("id", qid).execute().data[0]
        if any(cur.get(k) != r.get(k) for k in upd):
            skip += 1
            print("  SKIP (changed since read)", qid)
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
