"""
fr_translation_lot.py — in-session French translation of questions.explanation_fr.

No API call and no cost: Claude translates the exported lot inside a Claude Code
session (subscription), this script only moves data in and out of Supabase.
Rules and terminology: scripts/fr_translation_glossary.md.

  python scripts/fr_translation_lot.py progress
  python scripts/fr_translation_lot.py export <N> [topic substring]   # -> scripts/_fr_lots/lot_<ts>.json
  python scripts/fr_translation_lot.py apply <lot file>               # validates "fr" fields, writes the valid ones

Lot file: [{"id", "topic", "question_en", "explanation_en", "fr": ""}, ...]; fill "fr", then apply.
A translation is written only if it passes every check, and never over an existing explanation_fr.
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LOTS = ROOT / "scripts" / "_fr_lots"
TOPIC_ORDER = [
    "Ethics & Professional Standards", "Quantitative Methods", "Economics",
    "Financial Statement Analysis", "Corporate Issuers", "Equity Investments",
    "Fixed Income", "Derivatives", "Alternative Investments", "Portfolio Management",
]
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def _db():
    import logging
    logging.disable(logging.WARNING)
    from src.database import get_db
    return get_db().sb


def _rows(sb):
    rows, off = [], 0
    while True:
        r = (sb.table("questions").select("id,topic,source,question_en,explanation_en,explanation_fr")
             .range(off, off + 999).execute().data)
        rows += r
        off += 1000
        if len(r) < 1000:
            break
    return rows


def validate(en: str, fr: str) -> str | None:
    if not fr or not fr.strip():
        return "empty"
    if re.match(r"\s*(voici|here is|translation)\b", fr, re.I):
        return "preamble"
    ratio = len(fr) / max(len(en), 1)
    if len(en) > 60 and not 0.8 <= ratio <= 2.2:
        return f"length ratio {ratio:.2f}"
    missing = set(_NUM.findall(en)) - set(_NUM.findall(fr))
    if missing:
        return "numbers missing: " + ", ".join(sorted(missing)[:6])
    if en.count("|") != fr.count("|"):
        return "table structure changed"
    return None


def progress():
    rows = _rows(_db())
    tot, done = Counter(), Counter()
    for q in rows:
        tot[q["topic"]] += 1
        if (q["explanation_fr"] or "").strip():
            done[q["topic"]] += 1
    for t in TOPIC_ORDER + sorted(set(tot) - set(TOPIC_ORDER)):
        if tot[t]:
            print(f"{t:<34} {done[t]:>5} / {tot[t]:<5} {100 * done[t] / tot[t]:5.1f}%")
    print(f"{'TOTAL':<34} {sum(done.values()):>5} / {sum(tot.values()):<5} {100 * sum(done.values()) / sum(tot.values()):5.1f}%")


def export(n: int, topic: str | None):
    rows = [q for q in _rows(_db()) if (q["explanation_en"] or "").strip() and not (q["explanation_fr"] or "").strip()]
    if topic:
        rows = [q for q in rows if topic.lower() in (q["topic"] or "").lower()]
    rows.sort(key=lambda q: (TOPIC_ORDER.index(q["topic"]) if q["topic"] in TOPIC_ORDER else 99, q["id"]))
    lot = [{"id": q["id"], "topic": q["topic"], "question_en": (q["question_en"] or "")[:600],
            "explanation_en": q["explanation_en"], "fr": ""} for q in rows[:n]]
    LOTS.mkdir(exist_ok=True)
    path = LOTS / f"lot_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(lot, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path, len(lot), "items,", sum(len(x["explanation_en"]) for x in lot), "chars")


def apply(path: str):
    sb = _db()
    lot = json.loads(Path(path).read_text(encoding="utf-8"))
    written, rejected = 0, []
    for item in lot:
        cur = sb.table("questions").select("explanation_en,explanation_fr").eq("id", item["id"]).execute().data
        if not cur:
            rejected.append((item["id"], "unknown id"))
            continue
        cur = cur[0]
        if (cur["explanation_fr"] or "").strip():
            rejected.append((item["id"], "already translated"))
            continue
        if cur["explanation_en"] != item["explanation_en"]:
            rejected.append((item["id"], "explanation_en changed since export"))
            continue
        why = validate(item["explanation_en"], item.get("fr", ""))
        if why:
            rejected.append((item["id"], why))
            continue
        sb.table("questions").update({"explanation_fr": item["fr"].strip()}).eq("id", item["id"]).execute()
        written += 1
    print(f"written {written} / {len(lot)}")
    for qid, why in rejected:
        print("  REJECTED", qid[:8], why)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "progress"
    if cmd == "progress":
        progress()
    elif cmd == "export":
        export(int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd == "apply":
        apply(sys.argv[2])
    else:
        sys.exit(__doc__)
