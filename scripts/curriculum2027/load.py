"""
Load verified CFA 2027 curriculum questions into the "2027" universe.

Only items whose verification status is "ok" are loaded (after corrections).
Each row gets a deterministic id (uuid5 of its reference): re-running the
loader updates rows in place and never duplicates them. Classic rows are never
read for writing nor modified.

  python scripts/curriculum2027/load.py --target sqlite --db path.db 1 5 10
  python scripts/curriculum2027/load.py --target supabase 1 5 10          (production)
  add --dry-run to print what would be written.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corrections import apply_corrections  # noqa: E402
from extract import OUT_DIR  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NAMESPACE = uuid.UUID("6f1f6a3e-4c1b-5e0a-9d7e-2027cfa2027a")
SOURCE = "CFA Institute 2027 Curriculum"
UNIVERSE = "2027"
COLUMNS = ["id", "topic", "subtopic", "difficulty", "question_en", "option_a", "option_b", "option_c",
           "correct_answer", "explanation_en", "explanation_fr", "source", "universe",
           "source_ref", "module_no", "module", "item_type", "source_page", "meta"]


def build_rows(vols) -> list:
    rows = []
    for v in vols:
        data = json.load(open(os.path.join(OUT_DIR, f"items_V{v}.json"), encoding="utf-8"))
        ver = json.load(open(os.path.join(OUT_DIR, f"verify_V{v}.json"), encoding="utf-8"))["results"]
        items, applied = apply_corrections(data["items"])
        for it in items:
            res = ver[it["ref"]]
            if res["status"] != "ok":
                print(f"  skipped (not verified ok): {it['ref']} {res['findings']}")
                continue
            q = it["stem"]
            if it["vignette"]:
                q = "⟬V⟭\n" + it["vignette"] + "\n⟬/V⟭\n\n" + it["stem"]
            module = f"LM{it['lm']} · {it['lm_title']}"
            meta = {"volume": it["volume"], "lm_code": it["lm_code"], "block_title": it["block_title"],
                    "number": it["number"], "los": it["los"], "images": it["images"],
                    "corrections": applied.get(it["ref"], []), "pdf_page_index": res["pdf_page_index"]}
            rows.append({
                "id": str(uuid.uuid5(NAMESPACE, it["ref"])),
                "topic": it["topic"], "subtopic": it["lm_title"], "difficulty": "medium",
                "question_en": q, "option_a": it["options"][0], "option_b": it["options"][1],
                "option_c": it["options"][2], "correct_answer": it["answer"],
                "explanation_en": it["solution"], "explanation_fr": "", "source": SOURCE,
                "universe": UNIVERSE, "source_ref": it["ref"], "module_no": it["lm"], "module": module,
                "item_type": it["item_type"], "source_page": res["pdf_page_printed"], "meta": meta,
            })
    return rows


def validate(rows):
    from src.universe import topics
    allowed = set(topics(UNIVERSE))
    ids = set()
    for r in rows:
        assert r["topic"] in allowed, r["topic"]
        assert r["correct_answer"] in ("A", "B", "C"), r["source_ref"]
        assert all(r[k].strip() for k in ("question_en", "option_a", "option_b", "option_c", "explanation_en"))
        assert r["id"] not in ids
        ids.add(r["id"])


def stale_filter(vols):
    """Prefixes of the official refs of the loaded volumes (V01-, V05-...)."""
    return tuple(f"V{v:02d}-" for v in vols)


def load_sqlite(rows, path, vols):
    os.environ["WIB_FORCE_SQLITE"] = "1"
    os.environ["WIB_SQLITE_PATH"] = path
    from src.database import Database
    Database()  # creates / migrates the schema
    conn = sqlite3.connect(path)
    for r in rows:
        vals = [json.dumps(r[c], ensure_ascii=False) if c == "meta" else r[c] for c in COLUMNS]
        conn.execute(f"INSERT OR REPLACE INTO questions ({','.join(COLUMNS)}) "
                     f"VALUES ({','.join('?' * len(COLUMNS))})", vals)
    keep = {r["source_ref"] for r in rows}
    stale = [ref for (ref,) in conn.execute(
        "SELECT source_ref FROM questions WHERE universe=? AND source=?", (UNIVERSE, SOURCE))
        if ref and ref.startswith(stale_filter(vols)) and ref not in keep]
    for ref in stale:
        conn.execute("DELETE FROM questions WHERE universe=? AND source=? AND source_ref=?", (UNIVERSE, SOURCE, ref))
    if stale:
        print(f"  removed {len(stale)} rows no longer verified: {stale}")
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM questions WHERE universe=?", (UNIVERSE,)).fetchone()[0]
    conn.close()
    print(f"sqlite {path}: {len(rows)} rows upserted, {n} rows in universe {UNIVERSE}")


def load_supabase(rows, vols):
    import tomllib
    from supabase import create_client
    sec = tomllib.load(open(os.path.join(ROOT, ".streamlit", "secrets.toml"), "rb"))["supabase"]
    sb = create_client(sec["SUPABASE_URL"], sec["SUPABASE_SERVICE_KEY"])
    for i in range(0, len(rows), 100):
        chunk = rows[i:i + 100]
        sb.table("questions").upsert(chunk, on_conflict="id").execute()
        print(f"  upserted {i + len(chunk)}/{len(rows)}")
    keep = {r["source_ref"] for r in rows}
    existing = (sb.table("questions").select("source_ref").eq("universe", UNIVERSE)
                .eq("source", SOURCE).limit(10000).execute().data or [])
    stale = [e["source_ref"] for e in existing
             if e["source_ref"] and e["source_ref"].startswith(stale_filter(vols)) and e["source_ref"] not in keep]
    for ref in stale:
        sb.table("questions").delete().eq("universe", UNIVERSE).eq("source", SOURCE).eq("source_ref", ref).execute()
    if stale:
        print(f"  removed {len(stale)} rows no longer verified: {stale}")
    res = sb.table("questions").select("id", count="exact").eq("universe", UNIVERSE).limit(1).execute()
    print(f"supabase: {len(rows)} rows upserted, {res.count} rows in universe {UNIVERSE}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, ROOT)
    ap = argparse.ArgumentParser()
    ap.add_argument("vols", nargs="+", type=int)
    ap.add_argument("--target", choices=["sqlite", "supabase"], required=True)
    ap.add_argument("--db", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    rows = build_rows(a.vols)
    validate(rows)
    print(f"{len(rows)} rows ready ({', '.join(f'V{v}' for v in a.vols)})")
    if a.dry_run:
        print(json.dumps(rows[0], ensure_ascii=False, indent=1)[:1500])
        return
    if a.target == "sqlite":
        load_sqlite(rows, a.db, a.vols)
    else:
        load_supabase(rows, a.vols)


if __name__ == "__main__":
    main()
