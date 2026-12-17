"""
Classic bank correction, step 1 bis (session 74): defects missed by classic_defects.py.

The phase-3 review (data/curriculum2027/review/out_*.json) excluded some classic
questions for a real defect (explanation of another question, data not reproduced,
doubtful key...) in words the classic_defects.py patterns did not catch. Those rows
stayed live in the classic universe without correction. This script builds the same
batches as build.py for an explicit list of ids, numbered after the existing batches,
so the same reviewer instructions (INSTRUCTIONS.md), review.json and apply.py are used.

Source page: scripts/_fullbank_manifest.json (July full-bank audit, page per question),
then data/classic_fix/manifest.json, then the CFA_WEB caches (build.cfaweb_entries).

  python scripts/classic_fix/build_extra.py <ids.json> [--batch-size 12] [--category full_check]
  (ids.json: {"<id>": "<defect reason>"})
"""
import argparse
import datetime
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import FIELDS, OUT, ROOT, cfaweb_entries, cfaweb_pages, fetch_rows, render  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("ids")
    ap.add_argument("--batch-size", type=int, default=12)
    ap.add_argument("--category", default="missed_by_patterns",
                    help="defect category written on each item (full_check: no known defect, compare everything)")
    ap.add_argument("--prefix", default="batch",
                    help="second pass on ids already reviewed: batches/<prefix>_NN.json, backup_<prefix>.json "
                         "(apply.py --prefix <prefix> then uses its own results, review and log files)")
    a = ap.parse_args()
    todo = json.load(open(a.ids, encoding="utf-8"))
    if a.prefix == "batch":
        done = set(json.load(open(os.path.join(OUT, "review.json"), encoding="utf-8")))
        assert not (set(todo) & done), "some ids were already reviewed: use --prefix for a second pass"

    rows = fetch_rows(todo)
    assert len(rows) == len(todo), f"{len(todo) - len(rows)} ids not in production"
    assert all(r["universe"] == "classic" for r in rows.values()), "an id is not live in classic"
    bk = os.path.join(OUT, f"backup_{datetime.date.today().isoformat()}.json" if a.prefix == "batch"
                      else f"backup_{a.prefix}.json")
    old = json.load(open(bk, encoding="utf-8")) if os.path.exists(bk) else {}
    old.update({k: v for k, v in rows.items() if k not in old})
    json.dump(old, open(bk, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("backup:", bk, len(old))

    full = {x["id"]: (x["pdf"], x["page_idx"]) for x in
            json.load(open(os.path.join(ROOT, "scripts", "_fullbank_manifest.json"), encoding="utf-8"))}
    prev = {x["id"]: (x["source_pdf"], x["source_page_idx"]) for x in
            json.load(open(os.path.join(OUT, "manifest.json"), encoding="utf-8")) if x.get("source_pdf")}
    cfaweb, caches = cfaweb_entries()
    doc_cache, items = {}, []
    for qid, reason in todo.items():
        r = rows[qid]
        it = {k: r.get(k) for k in FIELDS}
        it["defect"] = {"categories": [a.category], "reason": reason, "answer_doubt": None}
        src = full.get(qid) or prev.get(qid)
        if src:
            pdf, p = src
            it["source_pdf"], it["source_page_idx"] = pdf, p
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
    json.dump(items, open(os.path.join(OUT, f"manifest_extra_{a.category}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    items.sort(key=lambda x: (x["source"], x.get("source_pdf") or "", x.get("source_page_idx") or 0))
    pre = a.prefix + "_"
    n = max([int(os.path.basename(f)[len(pre):len(pre) + 2])
             for f in glob.glob(os.path.join(OUT, "batches", pre + "*.json"))] or [0])
    first = n + 1
    for i in range(0, len(items), a.batch_size):
        n += 1
        json.dump(items[i:i + a.batch_size], open(os.path.join(OUT, "batches", f"{pre}{n:02d}.json"), "w",
                                                   encoding="utf-8"), ensure_ascii=False, indent=1)
    kinds = {"pdf": 0, "cfaweb": 0, "none": 0}
    for x in items:
        kinds["pdf" if x.get("source_pdf") else "cfaweb" if "cfaweb" in x else "none"] += 1
    print(len(items), "items, batches", first, "to", n, kinds)


if __name__ == "__main__":
    main()
