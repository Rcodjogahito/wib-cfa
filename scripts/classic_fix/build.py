"""
Classic bank correction (session 71), step 1: manifest + backup + source pages.

For each classic question listed in data/curriculum2027/review/classic_defects.json:
  - current production row (fresh from Supabase), saved as the rollback backup;
  - the recorded defect;
  - its source: PDF page (Kaplan, UWorld, Extra_QB, Kevin_Mock: page found by the
    session-47 matcher) rendered to PNG with its neighbours, or the CFA_WEB Vision
    transcription entry (session 65-67 caches) when the source is CFA_WEB.

Outputs (git-ignored): data/classic_fix/manifest.json, backup_<date>.json, png/, batches/.

  python scripts/classic_fix/build.py [--batch-size 20]
"""
import argparse
import collections
import datetime
import glob
import hashlib
import json
import os
import sys
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "classic_fix")
FIELDS = ["id", "topic", "subtopic", "difficulty", "question_en", "option_a", "option_b", "option_c",
          "correct_answer", "explanation_en", "explanation_fr", "source", "universe"]


def sb_client():
    from supabase import create_client
    sec = tomllib.load(open(os.path.join(ROOT, ".streamlit", "secrets.toml"), "rb"))["supabase"]
    return create_client(sec["SUPABASE_URL"], sec["SUPABASE_SERVICE_KEY"])


def fetch_rows(ids):
    sb = sb_client()
    rows = {}
    ids = list(ids)
    for i in range(0, len(ids), 100):
        for r in sb.table("questions").select("*").in_("id", ids[i:i + 100]).execute().data:
            rows[r["id"]] = r
    return rows


def cfaweb_entries():
    """id -> CFA_WEB cache entry (Vision transcription of the source page)."""
    out = {}
    rep = json.load(open(os.path.join(ROOT, "scripts", "_cfaweb_audit_v2_report.json"), encoding="utf-8"))
    caches = {}
    for d in ("_cache_cfaweb_qb", "_cache_cfaweb_mocks"):
        for f in glob.glob(os.path.join(ROOT, "scripts", d, "*.json")):
            caches.setdefault(os.path.basename(f), []).append(f)
    for r in rep:
        out[r["id"]] = r
    return out, caches


CFAWEB_DIRS = [os.path.join(os.path.dirname(ROOT), "CFA L1", "3. QB CFA WEB PAID-1000 MCQs"),
               os.path.join(os.path.dirname(ROOT), "CFA L1", "9. CFA WEB MOCKS-900 MCQs")]


def _cache_pdf(cache_name):
    stem = cache_name[:-5].replace("_", " ") + ".pdf"
    for d in CFAWEB_DIRS:
        p = os.path.join(d, stem)
        if os.path.exists(p):
            return p
    return None


def _norm(s):
    return " ".join((s or "").lower().split())[:80]


def cfaweb_pages(c, caches):
    """(pdf, page_idx) of the matched CFA_WEB question, plus its question-paper page
    for a mock answer key (MOCK n SSk ANS -> MOCK n SSk)."""
    out = []
    name = c.get("cache_file") or ""
    want_stem, want_n = _norm(c.get("cache_stem")), c.get("cache_n")
    for path in caches.get(name, []):
        entries = json.load(open(path, encoding="utf-8"))
        flat = []
        for e in entries:
            if "items" in e:
                flat += [dict(x, page_idx=e.get("page_idx")) for x in e["items"]]
            else:
                flat.append(e)
        hit = [e for e in flat if want_stem and _norm(e.get("stem")) == want_stem]
        if not hit:
            hit = [e for e in flat if want_n is not None and (e.get("qnum") == want_n or e.get("n") == want_n)]
        pdf = _cache_pdf(name)
        if hit and pdf and hit[0].get("page_idx") is not None:
            out.append((pdf, hit[0]["page_idx"]))
        if name.endswith("_ANS.json") and want_n is not None:
            qname = name.replace("_ANS.json", ".json")
            for qpath in caches.get(qname, []):
                for e in json.load(open(qpath, encoding="utf-8")):
                    if e.get("qnum") == want_n and e.get("page_idx") is not None and _cache_pdf(qname):
                        out.append((_cache_pdf(qname), e["page_idx"]))
                        break
    return out


def render(pdf, idx, png_dir, doc_cache):
    import fitz
    h = hashlib.md5(pdf.encode("utf-8")).hexdigest()[:10]
    path = os.path.join(png_dir, f"{h}_p{idx}.png")
    if not os.path.exists(path):
        if pdf not in doc_cache:
            doc_cache[pdf] = fitz.open(pdf)
        doc = doc_cache[pdf]
        if idx < 0 or idx >= len(doc):
            return None
        doc[idx].get_pixmap(matrix=fitz.Matrix(2.2, 2.2)).save(path)
    return path


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-size", type=int, default=20)
    a = ap.parse_args()
    os.makedirs(os.path.join(OUT, "png"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "batches"), exist_ok=True)

    defects = json.load(open(os.path.join(ROOT, "data", "curriculum2027", "review", "classic_defects.json"),
                             encoding="utf-8"))
    rows = fetch_rows(defects)
    assert len(rows) == len(defects), f"{len(defects) - len(rows)} defect ids not in production"
    stamp = datetime.date.today().isoformat()
    bk = os.path.join(OUT, f"backup_{stamp}.json")
    if not os.path.exists(bk):
        json.dump(rows, open(bk, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("backup:", bk, len(rows))

    match = {x["id"]: x for x in json.load(open(os.path.join(ROOT, "scripts", "_audit_match_report.json"),
                                                encoding="utf-8"))}
    cfaweb, caches = cfaweb_entries()
    doc_cache = {}
    items = []
    for qid, dfc in defects.items():
        r = rows[qid]
        it = {k: r.get(k) for k in FIELDS}
        it["defect"] = dfc
        m = match.get(qid, {})
        if m.get("status") == "matched":
            pdf, p = m["pdf"], m["best_page"]
            it["source_pdf"] = pdf
            it["source_page_idx"] = p
            it["pages"] = [x for x in (render(pdf, i, os.path.join(OUT, "png"), doc_cache)
                                       for i in (p - 1, p, p + 1, p + 2)) if x]
        elif qid in cfaweb:
            c = cfaweb[qid]
            it["cfaweb"] = {k: v for k, v in c.items() if k.startswith("cache_") or k in ("status", "score")}
            pages = []
            for pdf, idx in cfaweb_pages(c, caches):
                it.setdefault("source_pdfs", []).append({"pdf": pdf, "page_idx": idx})
                pages += [x for x in (render(pdf, i, os.path.join(OUT, "png"), doc_cache)
                                      for i in (idx - 1, idx, idx + 1)) if x and x not in pages]
            it["pages"] = pages
        else:
            it["source_missing"] = True
        items.append(it)
    for d in doc_cache.values():
        d.close()
    json.dump(items, open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # batches grouped by source so one reviewer works on one kind of document
    items.sort(key=lambda x: (x["source"], x.get("source_pdf") or "", x.get("source_page_idx") or 0))
    n = 0
    for i in range(0, len(items), a.batch_size):
        n += 1
        json.dump(items[i:i + a.batch_size], open(os.path.join(OUT, "batches", f"batch_{n:02d}.json"), "w",
                                                   encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(items), "items,", n, "batches;", collections.Counter(
        "pdf" if "pages" in x else "cfaweb" if "cfaweb" in x else "none" for x in items))


if __name__ == "__main__":
    main()
