"""Render more pages of a source PDF when the question, its exhibit or its answer is
not on the pages already provided.

  python scripts/classic_fix/render_page.py "<pdf path>" <page_idx> [<page_idx> ...]
  python scripts/classic_fix/render_page.py "<pdf path>" --find "words of the stem"

page_idx is 0-based. Prints the PNG paths (data/classic_fix/png/). --find searches the
PDF text layer (empty for scanned PDFs) and prints the matching page indexes.
"""
import hashlib
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PNG = os.path.join(ROOT, "data", "classic_fix", "png")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    pdf = sys.argv[1]
    doc = fitz.open(pdf)
    if sys.argv[2] == "--find":
        words = " ".join(sys.argv[3:]).lower().split()
        for i, page in enumerate(doc):
            text = " ".join(page.get_text().lower().split())
            if " ".join(words) in text:
                print("match page_idx", i)
        return
    os.makedirs(PNG, exist_ok=True)
    h = hashlib.md5(pdf.encode("utf-8")).hexdigest()[:10]
    for a in sys.argv[2:]:
        i = int(a)
        if not 0 <= i < len(doc):
            print("out of range", i, "(pages:", len(doc), ")")
            continue
        path = os.path.join(PNG, f"{h}_p{i}.png")
        if not os.path.exists(path):
            doc[i].get_pixmap(matrix=fitz.Matrix(2.2, 2.2)).save(path)
        print(path)


if __name__ == "__main__":
    main()
