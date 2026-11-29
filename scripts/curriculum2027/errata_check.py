"""
Map every 2027 errata entry (CFA Institute notice, Sept 2026) to the extracted
items and tell, for each, whether the ePub / PDF still carry the old text.

Entries transcribed by reading the errata PDF page by page (session 69).
Each entry: (id, volume, location, old fragment, new fragment).
Fragments are short, distinctive pieces of the "Replace" / "With" columns.
"""

from __future__ import annotations

import glob
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import OUT_DIR  # noqa: E402
from verify import PdfIndex, norm, plain  # noqa: E402

ERRATA = [
    ("Q01", 1, "LM1 p12 under Eq.5 (insert)", None, "simply calculate the average geometric return by dividing the terminal value"),
    ("Q02", 1, "LM1 p14 Exhibit 7", None, "1.2881x1.3130x1.6037"),
    ("Q03", 1, "LM2 p54 Case Study Exhibit 3", "USD/EUR 0.8186", "USD/EUR 1.2216"),
    ("Q04", 1, "LM3 p89 Exhibit 6", "The objective of the index", "Specify the objective of the index"),
    ("Q05", 1, "LM3 p90", "Total return indexes, which provide a more complete picture",
     "Total return indexes provide a more complete picture by also accounting"),
    ("Q06", 1, "LM3 p104", "such as Securities B and D) will be sold", "such as Securities B and E) will be sold"),
    ("Q07", 1, "LM4 p139 Question 2 Solution", None, "USD3,500 = USD800,000"),
    ("Q08", 1, "LM4 p141 Question 4 Solution", "2800000, 0, 0", "800000, 0, 0"),
    ("Q09", 1, "LM5 p193 Equation 3", "n/2-1/2", "n/2+1"),
    ("Q10", 1, "LM6 p287 Equation 30", None, None),
    ("Q11", 1, "LM6 p288 Exhibit 24", "0.1092", "0.03356"),
    ("Q12", 1, "LM8 p409 Question 2", "0.0006^0.5 = 0.240", "0.0240"),
    ("Q13", 1, "LM9 p465 Exhibit 11 Step 2", "percentiles were interpolated:",
     "using the convention that the last observation corresponds to the 100th percentile"),
    ("Q14", 1, "LM9 p465 Exhibit 11 Step 2", "between ranks 2 and 3", "between ranks 1 and 2"),
    ("Q15", 1, "LM9 p466 Exhibit 11 Step 2", "deviation is -25.58%", "deviation is -27.82%"),
    ("Q16", 1, "LM10 p560 Question 4 Solution", "Using Equation 23,", "Using an equation similar to Equation 23"),
    ("E01", 5, "LM6 p150", "Free cash flow to equity provides a direct alternative",
     "Free cash flow to equity provides an alternative to dividends as a measure"),
    ("S01", 10, "LM5 p116 Standard III(C)", None, "consistent with the stated objectives and constraints of the portfolio"),
]


def epub_text(vol: int) -> str:
    path = glob.glob(rf"D:/CLAUDE/Projet CFA/CFA L1_2027/eBook/*L1V{vol}.ePub")[0]
    z = zipfile.ZipFile(path)
    return norm(" ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xhtml")))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cache = {}
    for eid, vol, loc, old, new in ERRATA:
        if vol not in cache:
            items = json.load(open(os.path.join(OUT_DIR, f"items_V{vol}.json"), encoding="utf-8"))["items"]
            cache[vol] = (items, epub_text(vol), PdfIndex(vol))
        items, ep, pdf = cache[vol]
        hits = []
        for it in items:
            blob = norm(plain(" ".join([it["vignette"], it["stem"], it["solution"], *it["options"]])))
            for frag in (old, new):
                if frag and norm(frag) in blob:
                    hits.append(it["ref"])
                    break
        o_ep = norm(old) in ep if old else None
        n_ep = norm(new) in ep if new else None
        o_pdf = norm(old) in pdf.joined if old else None
        n_pdf = norm(new) in pdf.joined if new else None
        print(f"{eid} V{vol} {loc:38s} items={sorted(set(hits)) or '-'} | "
              f"ePub old={o_ep} new={n_ep} | PDF old={o_pdf} new={n_pdf}")


if __name__ == "__main__":
    main()
