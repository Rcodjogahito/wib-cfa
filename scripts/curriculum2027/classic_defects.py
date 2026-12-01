"""
Defects of the CLASSIC bank found by the phase-3 review (reviewers + main session).

Writes data/curriculum2027/review/classic_defects.json: one entry per classic question
with a likely wrong key, an explanation that belongs to another question, missing data,
or corrupted text. Input for a later correction of the classic universe (nothing is
changed here).

  python scripts/curriculum2027/classic_defects.py
"""

import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import OUT_DIR  # noqa: E402

R = os.path.join(OUT_DIR, "review")
CATS = [
    ("wrong_key", re.compile(r"key(ed)? (answer )?(is )?(wrong|incorrect)|wrong key|correct answer is|should be [ABC]\b|"
                             r"contradicts? (its own )?explanation|key contradicts", re.I)),
    ("explanation_mismatch", re.compile(r"explanation (belongs|does not match|doesn't match|is about|describes|from another|"
                                        r"for another|of another)|another question|different question", re.I)),
    ("missing_data", re.compile(r"missing|not shown|not given|not in the (text|stem|question)|not provided|placeholder|"
                                r"not self-contained", re.I)),
    ("corrupted_text", re.compile(r"garbl|truncat|stray|cut off|fragment|identical options|spills", re.I)),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    out = {}
    files = sorted(glob.glob(os.path.join(R, "out_*.json")))
    for f in files:
        for x in json.load(open(f, encoding="utf-8")):
            text = (x.get("reason") or "") + " " + (x.get("answer_doubt") or "")
            cats = [c for c, rx in CATS if rx.search(text)]
            if x.get("answer_doubt") and "wrong_key" not in cats and not x["include"]:
                cats.append("doubtful_key")
            if cats:
                out[x["id"]] = {"categories": cats, "reason": x.get("reason"), "answer_doubt": x.get("answer_doubt"),
                                "source_file": os.path.basename(f)}
    ov = os.path.join(R, "overrides.json")
    if os.path.exists(ov):
        for qid, o in json.load(open(ov, encoding="utf-8")).items():
            t = o["reason"]
            cats = [c for c, rx in CATS if rx.search(t)] or ["other"]
            out.setdefault(qid, {"categories": [], "reason": t, "answer_doubt": None, "source_file": "overrides.json"})
            out[qid]["categories"] = sorted(set(out[qid]["categories"]) | set(cats))
    json.dump(out, open(os.path.join(R, "classic_defects.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    c = collections.Counter(cat for v in out.values() for cat in v["categories"])
    print(len(out), "classic questions with a recorded defect:", dict(c))


if __name__ == "__main__":
    main()
