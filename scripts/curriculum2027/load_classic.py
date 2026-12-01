"""
Phase 3 loader: copy the classic questions kept for 2027 into the "2027" universe.

Kept (decision of Codjo, 2026-11-30: only what was reviewed one by one) =
items included by the per-question review (review/out_NN.json) + the
auto-accepted items of the audit sample judged good (review/out_audit.json).
The other auto-accepted items (tiers A/B of classic_map.py) wait for a review;
--include-auto would load them too. Every copy keeps a link to its classic original
(meta.classic_id) and the reason of its mapping. The classic universe is only
read, never written.

Each copy gets a deterministic id (uuid5 of "classic:<classic id>"): re-running
updates the copies in place (e.g. after a correction of the classic original)
and removes the copies that are no longer kept.

  python scripts/curriculum2027/load_classic.py --target sqlite --db path.db
  python scripts/curriculum2027/load_classic.py --target supabase
  add --dry-run to print the plan without writing.
"""

from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import sqlite3
import sys
import re
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classic_map import CORPUS, DECIDED, SNAPSHOT  # noqa: E402
from extract import OUT_DIR  # noqa: E402
from load import COLUMNS, NAMESPACE, ROOT, UNIVERSE  # noqa: E402

ORIGIN = "classic"
REVIEW_DIR = os.path.join(OUT_DIR, "review")


def review_decisions() -> dict:
    out = {}
    for f in sorted(glob.glob(os.path.join(REVIEW_DIR, "out_[0-9][0-9].json"))):
        for x in json.load(open(f, encoding="utf-8")):
            assert x["id"] not in out, f"duplicate review decision {x['id']}"
            out[x["id"]] = x
    return out


def manual_overrides() -> dict:
    """Decisions taken in the main session after cross-checking the reviewers
    (review/overrides.json: {id: {include, topic_2027, lm, reason}}); they win."""
    p = os.path.join(REVIEW_DIR, "overrides.json")
    if not os.path.exists(p):
        return {}
    return json.load(open(p, encoding="utf-8"))


def audit_exclusions() -> dict:
    """Auto-accepted items that the audit sample found wrong are excluded too."""
    p = os.path.join(REVIEW_DIR, "out_audit.json")
    if not os.path.exists(p):
        return {}
    return {x["id"]: x for x in json.load(open(p, encoding="utf-8"))}


def _dup_key(stem: str, options: list) -> str:
    t = (stem or "") + " | " + " | ".join(o or "" for o in options)
    t = re.sub(r"[⟦⟧⟪⟫]|⟬/?V⟭|\{\{IMG:[^}]*\}\}", " ", t)
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _stem_key(stem: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"[⟦⟧⟪⟫]|⟬/?V⟭|\{\{IMG:[^}]*\}\}", " ", stem or "").lower())


def official_keys():
    """Keys of the official 2027 items: a classic copy of an official question is dropped
    (the official version, verified against the curriculum, is kept)."""
    full, stems = set(), []
    for v in range(1, 11):
        for it in json.load(open(os.path.join(OUT_DIR, f"items_V{v}.json"), encoding="utf-8"))["items"]:
            full.add(_dup_key(it["stem"], it["options"]))
            s = _stem_key(it["stem"])
            if len(s) > 80:
                stems.append(s)
    return full, stems


def build_rows(require_complete: bool = True, reviewed_only: bool = True) -> tuple[list, dict]:
    snap = {q["id"]: q for q in json.load(open(SNAPSHOT, encoding="utf-8"))}
    titles = {(c["topic"], c["lm"]): c["title"] for c in json.load(open(CORPUS, encoding="utf-8"))}
    decided = json.load(open(DECIDED, encoding="utf-8"))
    review = review_decisions()
    audit = audit_exclusions()
    stats = collections.Counter()
    rows = []
    off_full, off_stems = official_keys()

    # 1. decision for every classic item: (status, topic, lm, mapping)
    #    status: "keep" | "excluded" | "unreviewed"
    decisions = {}
    for d in decided:
        if d["tier"] == "R":
            r = review.get(d["id"])
            if r is None:
                if require_complete:
                    raise SystemExit(f"review missing for {d['id']}")
                decisions[d["id"]] = ("unreviewed", None, None, None)
            elif not r["include"]:
                decisions[d["id"]] = ("excluded", None, None, None)
            else:
                decisions[d["id"]] = ("keep", r["topic_2027"], r["lm"],
                                      {"tier": "R", "review": r["reason"], "confidence": r["confidence"]})
        elif d["id"] in review:   # auto-accepted item reviewed one by one (batches 17+)
            r = review[d["id"]]
            if not r["include"]:
                decisions[d["id"]] = ("excluded", None, None, None)
            else:
                decisions[d["id"]] = ("keep", r["topic_2027"], r["lm"],
                                      {"tier": d["tier"], "review": r["reason"], "confidence": r["confidence"]})
        else:
            a = audit.get(d["id"])
            if a is not None and not a["include"]:
                decisions[d["id"]] = ("excluded", None, None, None)
            elif a is not None:   # audited one by one: as reliable as the review
                decisions[d["id"]] = ("keep", a["topic_2027"], a["lm"],
                                      {"tier": d["tier"], "audit": a["reason"], "confidence": a["confidence"]})
            elif reviewed_only:
                decisions[d["id"]] = ("unreviewed", None, None, None)
            else:
                decisions[d["id"]] = ("keep", d["topic"], d.get("lm"),
                                      {"tier": d["tier"], "rule": d["why"], "classifier_top": d["top"][:3]})

    # manual decisions of the main session win over the reviewers'
    for qid, ov in manual_overrides().items():
        if qid not in decisions:
            raise SystemExit(f"override for an unknown classic id {qid}")
        if not ov["include"]:
            decisions[qid] = ("excluded", None, None, None)
        else:
            decisions[qid] = ("keep", ov["topic_2027"], ov["lm"], {"override": ov["reason"]})

    # 2. duplicates: one copy per group; a group is excluded if any reviewer excluded a copy
    groups = collections.defaultdict(list)
    for d in decided:
        q = snap[d["id"]]
        groups[_dup_key(q["question_en"], [q["option_a"], q["option_b"], q["option_c"]])].append(d["id"])
    chosen = set()
    for k, ids in groups.items():
        sts = [decisions[i][0] for i in ids]
        if len(ids) > 1 and "excluded" in sts:
            stats["duplicate group excluded (a copy was excluded)"] += len([s for s in sts if s == "keep"])
            continue
        keep = sorted(i for i in ids if decisions[i][0] == "keep")
        if keep:
            chosen.add(keep[0])
            stats["duplicate of another classic question"] += len(keep) - 1

    for d in sorted(decided, key=lambda x: x["id"]):
        q = snap[d["id"]]
        status, topic, lm, mapping = decisions[d["id"]]
        if status != "keep":
            stats[f"{d['tier'] if d['tier'] == 'R' else 'A/B'} {status}"] += 1
            continue
        if d["id"] not in chosen:
            continue
        if topic == "Ethical and Professional Standards" and lm is None:
            lm = 10   # a case involving several Standards (review rule 4)
        s = _stem_key(q["question_en"])
        if _dup_key(q["question_en"], [q["option_a"], q["option_b"], q["option_c"]]) in off_full or \
                (len(s) > 80 and any(o in s or s in o for o in off_stems)):
            stats["same as an official 2027 question"] += 1
            continue
        stats[f"kept ({'review' if 'review' in mapping else 'audit'})"] += 1
        meta = {"origin": ORIGIN, "classic_id": q["id"], "classic_topic": q["topic"],
                "classic_subtopic": q.get("subtopic"), "mapping": mapping}
        title = titles.get((topic, lm)) if lm else None
        rows.append({
            "id": str(uuid.uuid5(NAMESPACE, f"classic:{q['id']}")),
            "topic": topic, "subtopic": title, "difficulty": q.get("difficulty") or "medium",
            "question_en": q["question_en"], "option_a": q["option_a"], "option_b": q["option_b"],
            "option_c": q["option_c"], "correct_answer": (q["correct_answer"] or "").strip().upper(),
            "explanation_en": q.get("explanation_en") or "", "explanation_fr": q.get("explanation_fr") or "",
            "source": q.get("source") or "WIB", "universe": UNIVERSE, "source_ref": None,
            "module_no": lm, "module": f"LM{lm} · {title}" if title else None,
            "item_type": "classic", "source_page": None, "meta": meta,
        })
    return rows, stats


def validate(rows):
    sys.path.insert(0, ROOT)
    from src.universe import topics
    allowed = set(topics(UNIVERSE))
    ids = set()
    for r in rows:
        assert r["topic"] in allowed, r["topic"]
        assert r["correct_answer"] in ("A", "B", "C"), r["meta"]["classic_id"]
        assert all((r[k] or "").strip() for k in ("question_en", "option_a", "option_b", "option_c")), r["meta"]["classic_id"]
        assert r["source"] != "CFA Institute 2027 Curriculum"
        assert r["id"] not in ids
        ids.add(r["id"])


def load_sqlite(rows, path):
    os.environ["WIB_FORCE_SQLITE"] = "1"
    os.environ["WIB_SQLITE_PATH"] = path
    sys.path.insert(0, ROOT)
    from src.database import Database
    Database()
    conn = sqlite3.connect(path)
    for r in rows:
        vals = [json.dumps(r[c], ensure_ascii=False) if c == "meta" else r[c] for c in COLUMNS]
        conn.execute(f"INSERT OR REPLACE INTO questions ({','.join(COLUMNS)}) "
                     f"VALUES ({','.join('?' * len(COLUMNS))})", vals)
    keep = {r["id"] for r in rows}
    stale = [i for (i, m) in conn.execute("SELECT id, meta FROM questions WHERE universe=? AND item_type='classic'",
                                          (UNIVERSE,)) if i not in keep and json.loads(m or "{}").get("origin") == ORIGIN]
    for i in stale:
        conn.execute("DELETE FROM questions WHERE id=? AND universe=? AND item_type='classic'", (i, UNIVERSE))
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM questions WHERE universe=? AND item_type='classic'", (UNIVERSE,)).fetchone()[0]
    conn.close()
    print(f"sqlite {path}: {len(rows)} copies upserted, {len(stale)} stale removed, {n} classic copies in 2027")


def load_supabase(rows):
    import tomllib

    from supabase import create_client
    sec = tomllib.load(open(os.path.join(ROOT, ".streamlit", "secrets.toml"), "rb"))["supabase"]
    sb = create_client(sec["SUPABASE_URL"], sec["SUPABASE_SERVICE_KEY"])
    for i in range(0, len(rows), 200):
        sb.table("questions").upsert(rows[i:i + 200], on_conflict="id").execute()
        print(f"  upserted {min(i + 200, len(rows))}/{len(rows)}")
    keep = {r["id"] for r in rows}
    existing, start = [], 0
    while True:
        page = (sb.table("questions").select("id,meta").eq("universe", UNIVERSE).eq("item_type", "classic")
                .order("id").range(start, start + 999).execute().data or [])
        existing += page
        if len(page) < 1000:
            break
        start += 1000
    stale = [e["id"] for e in existing if e["id"] not in keep and (e.get("meta") or {}).get("origin") == ORIGIN]
    for i in stale:
        sb.table("questions").delete().eq("id", i).eq("universe", UNIVERSE).eq("item_type", "classic").execute()
    res = sb.table("questions").select("id", count="exact").eq("universe", UNIVERSE).eq("item_type", "classic").limit(1).execute()
    print(f"supabase: {len(rows)} copies upserted, {len(stale)} stale removed, {res.count} classic copies in 2027")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["sqlite", "supabase"], required=True)
    ap.add_argument("--db", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--partial", action="store_true", help="allow missing reviews (sqlite tests only)")
    ap.add_argument("--include-auto", action="store_true",
                    help="also load auto-accepted items not reviewed one by one (not the current policy)")
    a = ap.parse_args()
    if a.partial and a.target == "supabase":
        raise SystemExit("--partial is not allowed for production")
    rows, stats = build_rows(require_complete=not a.partial, reviewed_only=not a.include_auto)
    validate(rows)
    print(dict(stats))
    print(f"{len(rows)} copies ready; by topic:", dict(collections.Counter(r['topic'] for r in rows)))
    if a.dry_run:
        return
    if a.target == "sqlite":
        load_sqlite(rows, a.db)
    else:
        load_supabase(rows)


if __name__ == "__main__":
    main()
