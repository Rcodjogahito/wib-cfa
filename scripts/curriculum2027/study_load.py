"""
Load the phase-4 study content of the 2027 universe.

  study_items  'module'  one per LM: title, LOS (module + per section)            (all 102 LMs)
               'note'    the study note of the LM (Markdown)                      (reviewed LMs only)
               'formula' one per formula of the formula sheet                     (reviewed LMs only)
  flashcards   glossary cards: official glossary term -> official definition,
               attached to the first LM whose text links to the term              (all volumes)
               formula cards: formula name -> formula + "where" lines             (reviewed LMs only)

"Reviewed" = listed in data/curriculum2027/study/reviewed.json (an LM enters it only after its
independent verification and a clean study_check.py run). Every note and formula sheet is checked
again here (study_check) and the load stops on any error.

  python scripts/curriculum2027/study_load.py --target sqlite --db wib_cfa.db
  python scripts/curriculum2027/study_load.py --target supabase          (production)
  add --dry-run to print the counts only.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import ROOT  # noqa: E402
from load import NAMESPACE  # noqa: E402
from study_check import check  # noqa: E402
from study_extract import STUDY_DIR  # noqa: E402

UNIVERSE = "2027"
GLOSSARY_SOURCE = "CFA Institute 2027 Curriculum glossary"


def _lines(formula: str) -> str:
    """A plain-text formula written on stacked lines ("Current assets / Minus: ...") keeps its line
    breaks in Markdown (a single newline would join the lines)."""
    if "\n" not in formula or "⟪" in formula or "⟦" in formula:
        return formula
    return "  \n".join(l.strip() for l in formula.splitlines() if l.strip())


def _lm_key(m) -> str:
    return f"V{m['volume']:02d}_LM{m['lm']:02d}"


def build():
    mods = json.load(open(os.path.join(STUDY_DIR, "modules.json"), encoding="utf-8"))
    gloss = json.load(open(os.path.join(STUDY_DIR, "glossary.json"), encoding="utf-8"))
    rpath = os.path.join(STUDY_DIR, "reviewed.json")
    reviewed = set(json.load(open(rpath, encoding="utf-8"))) if os.path.exists(rpath) else set()
    items, cards, errors = [], [], []
    for m in mods:
        key = _lm_key(m)
        items.append({"id": f"module:{key}", "universe": UNIVERSE, "topic": m["topic"], "lm": m["lm"],
                      "kind": "module", "position": 0, "title": m["title"], "body_md": "",
                      "meta": {"volume": m["volume"], "code": m["code"], "los": m["los"],
                               "sections": m["sections"], "has_note": key in reviewed}})
        if key not in reviewed:
            continue
        errs = check(key)
        if errs:
            errors += errs
            continue
        note = open(os.path.join(STUDY_DIR, "notes", key + ".md"), encoding="utf-8").read()
        items.append({"id": f"note:{key}", "universe": UNIVERSE, "topic": m["topic"], "lm": m["lm"],
                      "kind": "note", "position": 0, "title": m["title"], "body_md": note,
                      "meta": {"volume": m["volume"], "code": m["code"]}})
        forms = json.load(open(os.path.join(STUDY_DIR, "formulas", key + ".json"), encoding="utf-8"))
        for i, f in enumerate(forms, 1):
            items.append({"id": f"formula:{key}:{i:03d}", "universe": UNIVERSE, "topic": m["topic"],
                          "lm": m["lm"], "kind": "formula", "position": i, "title": f["name"],
                          "body_md": _lines(f["formula"]),
                          "meta": {"volume": m["volume"], "where": f.get("where") or [],
                                   "section": f.get("section") or ""}})
            back = _lines(f["formula"])
            if f.get("where"):
                back += "\n\n" + "\n".join("- " + w for w in f["where"])
            cards.append({"id": str(uuid.uuid5(NAMESPACE, f"formula:{key}:{i:03d}")), "topic": m["topic"],
                          "concept_en": f["name"], "definition_en": back, "definition_fr": None,
                          "example_en": None, "formula": None, "universe": UNIVERSE, "lm": m["lm"],
                          "meta": {"kind": "formula", "volume": m["volume"], "section": f.get("section") or ""}})
    topic_of = {m["volume"]: m["topic"] for m in mods}
    for g in gloss:
        if not g["lms"] or not g["definition"]:
            errors.append(f"glossary V{g['volume']} {g['term']}: no module link or empty definition")
            continue
        cards.append({"id": str(uuid.uuid5(NAMESPACE, f"gloss:V{g['volume']:02d}:{g['id']}")),
                      "topic": topic_of[g["volume"]], "concept_en": g["term"], "definition_en": g["definition"],
                      "definition_fr": None, "example_en": None, "formula": None, "universe": UNIVERSE,
                      "lm": g["lms"][0],
                      "meta": {"kind": "glossary", "volume": g["volume"], "lms": g["lms"], "source": GLOSSARY_SOURCE}})
    ids = [c["id"] for c in cards]
    if len(ids) != len(set(ids)):
        errors.append("duplicate flashcard ids")
    return items, cards, errors, reviewed


def load_sqlite(items, cards, path):
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cols = [r[1] for r in cur.execute("PRAGMA table_info(flashcards)").fetchall()]
    for col, typ in (("lm", "INTEGER"), ("meta", "TEXT")):
        if col not in cols:
            cur.execute(f"ALTER TABLE flashcards ADD COLUMN {col} {typ}")
    cur.execute("""CREATE TABLE IF NOT EXISTS study_items (id TEXT PRIMARY KEY, universe TEXT NOT NULL,
                   topic TEXT NOT NULL, lm INTEGER NOT NULL, kind TEXT NOT NULL, position INTEGER NOT NULL
                   DEFAULT 0, title TEXT NOT NULL, body_md TEXT NOT NULL DEFAULT '', meta TEXT,
                   updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    cur.execute("DELETE FROM study_items WHERE universe=?", (UNIVERSE,))
    cur.execute("DELETE FROM flashcards WHERE universe=?", (UNIVERSE,))
    for r in items:
        cur.execute("INSERT INTO study_items (id,universe,topic,lm,kind,position,title,body_md,meta) "
                    "VALUES (?,?,?,?,?,?,?,?,?)", (r["id"], r["universe"], r["topic"], r["lm"], r["kind"],
                                                   r["position"], r["title"], r["body_md"], json.dumps(r["meta"])))
    for c in cards:
        cur.execute("INSERT INTO flashcards (id,topic,concept_en,definition_en,definition_fr,example_en,formula,"
                    "universe,lm,meta) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (c["id"], c["topic"], c["concept_en"], c["definition_en"], c["definition_fr"],
                     c["example_en"], c["formula"], c["universe"], c["lm"], json.dumps(c["meta"])))
    conn.commit()
    conn.close()
    print(f"sqlite {path}: {len(items)} study items, {len(cards)} flashcards (universe {UNIVERSE})")


def load_supabase(items, cards):
    import tomllib
    from supabase import create_client
    sec = tomllib.load(open(os.path.join(ROOT, ".streamlit", "secrets.toml"), "rb"))["supabase"]
    sb = create_client(sec["SUPABASE_URL"], sec["SUPABASE_SERVICE_KEY"])
    for table, rows in (("study_items", items), ("flashcards", cards)):
        for i in range(0, len(rows), 200):
            sb.table(table).upsert(rows[i:i + 200], on_conflict="id").execute()
        keep = {r["id"] for r in rows}
        existing, start = [], 0
        while True:
            page = (sb.table(table).select("id").eq("universe", UNIVERSE).order("id")
                    .range(start, start + 999).execute().data or [])
            existing += [e["id"] for e in page]
            if len(page) < 1000:
                break
            start += 1000
        stale = [e for e in existing if e not in keep]
        for i in range(0, len(stale), 100):
            sb.table(table).delete().in_("id", stale[i:i + 100]).eq("universe", UNIVERSE).execute()
        res = sb.table(table).select("id", count="exact").eq("universe", UNIVERSE).limit(1).execute()
        print(f"supabase {table}: {len(rows)} upserted, {len(stale)} stale removed, {res.count} rows in {UNIVERSE}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["sqlite", "supabase"], required=True)
    ap.add_argument("--db", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    items, cards, errors, reviewed = build()
    kinds = {}
    for r in items:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    ck = {}
    for c in cards:
        ck[c["meta"]["kind"]] = ck.get(c["meta"]["kind"], 0) + 1
    print(f"reviewed LMs: {len(reviewed)} | study items {kinds} | flashcards {ck}")
    if errors:
        for e in errors:
            print("ERROR", e)
        sys.exit("load stopped: fix the errors above")
    if a.dry_run:
        return
    if a.target == "sqlite":
        load_sqlite(items, cards, a.db or os.path.join(ROOT, "wib_cfa.db"))
    else:
        load_supabase(items, cards)


if __name__ == "__main__":
    main()
