"""
Classic bank correction, step 4: hide exact duplicates in the live classic universe.

A group = live 'classic' rows with the same stem and the same set of options
(compared on lowercase letters and digits only). Every group must agree on the
answer text, otherwise the script stops. One row per group is kept:
  1. a row corrected and verified by the classic_fix review (applied.json, kind 'patch'),
  2. otherwise the row with the longest explanation,
  3. tie: the smallest id.
The others go to universe 'classic_hidden' (row and answer history kept).

  python scripts/classic_fix/dedup.py            (dry run: plan written to data/classic_fix/dedup_plan.json)
  python scripts/classic_fix/dedup.py --apply    (hides, re-reads every row, logs to dedup_applied.json)
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import OUT, sb_client  # noqa: E402

HIDDEN = "classic_hidden"


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def live_classic(sb):
    rows, off = [], 0
    while True:
        d = sb.table("questions").select("*").eq("universe", "classic").order("id").range(off, off + 999).execute().data
        rows += d
        off += 1000
        if len(d) < 1000:
            return rows


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    sb = sb_client()
    applied = json.load(open(os.path.join(OUT, "applied.json"), encoding="utf-8"))
    verified = {i for i, v in applied.items() if v["kind"] == "patch"}

    groups = collections.defaultdict(list)
    for r in live_classic(sb):
        groups[(norm(r["question_en"]), tuple(sorted(norm(r["option_" + k]) for k in "abc")))].append(r)
    plan = []
    for rows in groups.values():
        if len(rows) < 2:
            continue
        answers = {norm(r["option_" + r["correct_answer"].lower()]) for r in rows}
        if len(answers) > 1:
            sys.exit(f"answer conflict in group {[r['id'] for r in rows]}: inspect by hand")
        keep = sorted(rows, key=lambda r: (r["id"] not in verified, -len(r["explanation_en"] or ""), r["id"]))[0]
        for r in rows:
            if r["id"] != keep["id"]:
                plan.append({"id": r["id"], "keep": keep["id"], "source": r["source"], "keep_source": keep["source"]})
    json.dump(plan, open(os.path.join(OUT, "dedup_plan.json"), "w", encoding="utf-8"), indent=1)
    print(f"groups {len({p['keep'] for p in plan})}, rows to hide {len(plan)}")
    if not a.apply:
        return

    log_path = os.path.join(OUT, "dedup_applied.json")
    log = json.load(open(log_path, encoding="utf-8")) if os.path.exists(log_path) else {}
    for p in plan:
        if p["id"] in log:
            continue
        sb.table("questions").update({"universe": HIDDEN}).eq("id", p["id"]).eq("universe", "classic").execute()
        after = sb.table("questions").select("universe").eq("id", p["id"]).execute().data[0]
        keep = sb.table("questions").select("universe").eq("id", p["keep"]).execute().data[0]
        ok = after["universe"] == HIDDEN and keep["universe"] == "classic"
        print(("  OK  " if ok else "  FAIL"), p["id"], "kept", p["keep"])
        if ok:
            log[p["id"]] = {"keep": p["keep"]}
            json.dump(log, open(log_path, "w", encoding="utf-8"), indent=1)
    print("hidden as duplicates:", len(log))


if __name__ == "__main__":
    main()
