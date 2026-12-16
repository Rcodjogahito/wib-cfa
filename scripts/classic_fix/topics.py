"""
Classic bank correction, step 5: fix wrong topic labels in the classic universe.

The classic universe follows the 2026 curriculum. Every classic question copied
into the 2027 universe got a reviewed 2027 topic and module (meta.classic_id).
The 2026 home of a 2027 module is the topic most classic copies of that module
carry (Ethics excluded, Ethics being the old default label). A classic row whose
topic differs from that home is a candidate; each candidate is then decided one
by one in data/classic_fix/topic_decisions.json ({id: new_topic or "keep"}),
because some 2026 chapters moved topic in 2027 (indexes, company analysis...).

  python scripts/classic_fix/topics.py export   (candidates -> topic_candidates.json + .txt)
  python scripts/classic_fix/topics.py apply    (dry run of the decisions)
  python scripts/classic_fix/topics.py apply --apply
        (writes only when the row still has the exported topic, re-reads it,
         logs to topic_applied.json)
  python scripts/classic_fix/topics.py extra [--apply]
        (classic rows with no 2027 copy, labelled Ethics by mistake: decisions read
         from topic_decisions_extra.json {id prefix: new_topic}, same checks and log)

user_progress is left as it is: it only counts finished sessions (a diagnostic
counts once it is complete), so it cannot be rebuilt from user_attempts.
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

CLASSIC_TOPICS = [
    "Ethics & Professional Standards", "Quantitative Methods", "Economics",
    "Financial Statement Analysis", "Corporate Issuers", "Equity Investments",
    "Fixed Income", "Derivatives", "Alternative Investments", "Portfolio Management",
]
CAND = os.path.join(OUT, "topic_candidates.json")
DEC = os.path.join(OUT, "topic_decisions.json")
LOG = os.path.join(OUT, "topic_applied.json")


def fetch(sb, table, cols, **eq):
    rows, off = [], 0
    while True:
        q = sb.table(table).select(cols)
        for k, v in eq.items():
            q = q.in_(k, v) if isinstance(v, list) else q.eq(k, v)
        d = q.order("id").range(off, off + 999).execute().data
        rows += d
        off += 1000
        if len(d) < 1000:
            return rows


def short(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n] + "…"


def export(sb):
    classic = {r["id"]: r for r in fetch(sb, "questions", "*", universe=["classic", "classic_hidden"])}
    copies = fetch(sb, "questions", "id,topic,module_no,module,meta", universe=["2027", "2027_hidden"])
    link = {}
    for c in copies:
        cid = (c.get("meta") or {}).get("classic_id")
        if cid in classic:
            link[cid] = c
    count = collections.defaultdict(collections.Counter)
    for cid, c in link.items():
        t = classic[cid]["topic"]
        if not t.startswith("Ethics") or c["topic"].startswith("Ethical"):
            count[(c["topic"], c["module_no"])][t] += 1
    home = {k: v.most_common(1)[0][0] for k, v in count.items()}
    cands = []
    for cid, c in link.items():
        r = classic[cid]
        h = home.get((c["topic"], c["module_no"]))
        if h and r["topic"] != h:
            cands.append({
                "id": cid, "topic": r["topic"], "subtopic": r.get("subtopic"), "universe": r["universe"],
                "home": h, "t2027": c["topic"], "module": c["module"],
                "q": short(r["question_en"], 260),
                "opts": [short(r["option_" + k], 70) for k in "abc"],
            })
    cands.sort(key=lambda x: (x["topic"].startswith("Ethics"), x["topic"], x["module"] or "", x["id"]))
    json.dump(cands, open(CAND, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(CAND[:-5] + ".txt", "w", encoding="utf-8") as f:
        for x in cands:
            f.write(f"{x['id'][:8]} | {x['topic']} -> home {x['home']} | {x['module']} | sub={x['subtopic']}\n"
                    f"   {x['q']}\n   A) {x['opts'][0]} B) {x['opts'][1]} C) {x['opts'][2]}\n")
    print(f"{len(link)} linked rows, {len(cands)} candidates -> {CAND}")


def apply(sb, write):
    cands = {c["id"]: c for c in json.load(open(CAND, encoding="utf-8"))}
    dec = json.load(open(DEC, encoding="utf-8"))
    missing = [i for i in cands if i not in dec]
    bad = {i: v for i, v in dec.items() if v != "keep" and v not in CLASSIC_TOPICS}
    if missing or bad or set(dec) - set(cands):
        sys.exit(f"decisions incomplete: missing={len(missing)} bad={bad} extra={set(dec) - set(cands)}")
    todo = {i: v for i, v in dec.items() if v != "keep" and v != cands[i]["topic"]}
    moves = collections.Counter((cands[i]["topic"], v) for i, v in todo.items())
    for (a, b), n in moves.most_common():
        print(f"{n:4d}  {a} -> {b}")
    print(f"{len(todo)} changes, {len(dec) - len(todo)} kept")
    if not write:
        return
    log = json.load(open(LOG, encoding="utf-8")) if os.path.exists(LOG) else {}
    for i, new in todo.items():
        cur = sb.table("questions").select("topic").eq("id", i).execute().data[0]["topic"]
        if cur != cands[i]["topic"]:
            print(f"skip {i}: topic is now {cur}")
            continue
        sb.table("questions").update({"topic": new}).eq("id", i).execute()
        back = sb.table("questions").select("topic").eq("id", i).execute().data[0]["topic"]
        assert back == new, i
        log[i] = {"old": cands[i]["topic"], "new": new, "at": datetime.datetime.utcnow().isoformat()}
    json.dump(log, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"done, {len(log)} rows logged in {LOG}")


def extra(sb, write):
    dec = json.load(open(os.path.join(OUT, "topic_decisions_extra.json"), encoding="utf-8"))
    rows = fetch(sb, "questions", "id,topic", universe="classic")
    linked = {(c.get("meta") or {}).get("classic_id")
              for c in fetch(sb, "questions", "meta", universe=["2027", "2027_hidden"])}
    log = json.load(open(LOG, encoding="utf-8")) if os.path.exists(LOG) else {}
    todo = {}
    for pre, new in dec.items():
        hit = [r for r in rows if r["id"].startswith(pre)]
        assert len(hit) == 1, pre
        r = hit[0]
        assert new in CLASSIC_TOPICS and r["id"] not in linked and r["topic"].startswith("Ethics"), pre
        todo[r["id"]] = new
    print(collections.Counter(todo.values()), len(todo))
    if not write:
        return
    for i, new in todo.items():
        sb.table("questions").update({"topic": new}).eq("id", i).eq("topic", "Ethics & Professional Standards").execute()
        back = sb.table("questions").select("topic").eq("id", i).execute().data[0]["topic"]
        assert back == new, i
        log[i] = {"old": "Ethics & Professional Standards", "new": new, "at": datetime.datetime.utcnow().isoformat()}
    json.dump(log, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"done, {len(log)} rows logged in {LOG}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["export", "apply", "extra"])
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    sb = sb_client()
    {"export": lambda: export(sb), "apply": lambda: apply(sb, a.apply), "extra": lambda: extra(sb, a.apply)}[a.step]()


if __name__ == "__main__":
    main()
