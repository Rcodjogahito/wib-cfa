"""
Errata of the seven remaining volumes (CFA Institute notice, Sept 2026), read on
the rendered errata pages 17-38 (session 69). For each entry: does a bank item
contain the old or the new text? (fragments are distinctive plain-text pieces)
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import OUT_DIR  # noqa: E402
from verify import norm, plain  # noqa: E402

# (id, volume, lm, location, old fragment, new fragment)
ERRATA = [
    ("EC1", 2, 2, "p64 Example 2 Q2 solution", "sales of inventories can outpace production", "Inventory-sales ratios are low at the end of the Recovery"),
    ("EC2", 2, 2, "p64 Exhibit 9", "Begins to fall as sales recovery outpaces", "reaching low levels as sales recovery"),
    ("EC3", 2, 3, "p102 Question 4", "budget deficit is always expansionary", "budget deficit is usually expansionary"),
    ("EC4", 2, 5, "p155 Example 4 Q1 solution", "mostly by subnational actors", "mostly by non-state actors"),
    ("CF1", 3, 4, "p98-99 Question 2", "This action increases the issuer", "This action decreases the issuer"),
    ("CF2", 3, 1, "p30", "the Netherlands (KPN)", "the Netherlands (PostNL)"),
    ("FS1", 4, 2, "p51-52 solution to Exhibit 2", "GBP600,00/GBP9,850,000", "GBP600,000/GBP9,850,000"),
    ("FS2", 4, 2, "p57 Example 5 Q2", "financing cash flows would have been higher in all three years", "investing cash flows would have been higher in all three years"),
    ("FS3", 4, 5, "p161 Exhibit 3", "Net cash used for financial activities (2,120)", "Net cash used for financial activities (2,220)"),
    ("FS4", 4, 8, "p262 Example 6 Exhibit 6", "so that the employees", "retained all or some of their awards"),
    ("FS5", 4, 9, "p284", "A deferred tax liability may be created only if", "A deferred tax asset may be created only if"),
    ("FS6", 4, 9, "p301 Example 6 Q1", "valuation allowance of USD2,321 million (see Exhibit 20)", "valuation allowance of USD2,321 million (see Exhibit 22)"),
    ("FS7", 4, 12, "p456 Exhibit 7", None, None),
    ("FI1", 6, 1, "p4 Question 1", "60/4 = 15", "4 = 1.5, four times per year"),
    ("FI2", 6, 3, "p77 Question 1 solution", "Secured corporate bonds", "Distressed debt"),
    ("FI3", 6, 4, "p93", "if the short position gain exceeds the repo rate", "does not lose more than the repo rate"),
    ("FI4", 6, 6, "p150", "4.1855", "4.1885"),
    ("FI5", 6, 7, "p169 Exhibit 4", "Vivivyu", "Price (per 100 of par)"),
    ("FI6", 6, 7, "p178-179 Eq 4 / Example 9", "stated as effective annual rates", "annualized by multiplying by 2"),
    ("FI7", 6, 8, "p196 Question 4", "0.0025", None),
    ("FI8", 6, 8, "p199 / p200 Example 3", "BRWA’s CP offers 0.2 bps", "offers 1.86 bps"),
    ("FI9", 6, 9, "p220 Question 4 solution", "1 + 0.095", "1 + 0.0095"),
    ("FI10", 6, 9, "p224 Example 3 / p226 Example 4 Q2", "1.0012587", "1.012587"),
    ("FI11", 6, 10, "p263 Practice Q7 option B", "2.8386 years", "2.8220 years"),
    ("FI12", 6, 10, "p264 Q2 solution", "PV(0.054,2,6.40,100,0)", "PV(0.074,2,6.40,100,0)"),
    ("FI13", 6, 11, "p274 Example 1", "8.86184", "8.86181"),
    ("FI14", 6, 12, "p306 Q1 solution", "0.04304", "0.04209"),
    ("FI15", 6, 12, "p311 Question 4", "0.0295,0.0345", "0.0295,0.0245"),
    ("FI16", 6, 12, "p316 Practice Q1", "For a 50 bps increase and decrease in yield", "For a 5 bps increase and decrease in yield"),
    ("FI17", 6, 13, "p323 Self-Assessment Q4", "downward shifted by 50 bps", "curve shifted by +50 bps"),
    ("FI18", 6, 13, "p333 Question 5", "For the upward shift, the duration contribution", "For the downward shift, the duration contribution"),
    ("FI19", 6, 13, "p340 Question 1 solution", "in non-statistical models", "in statistical models"),
    ("FI20", 6, 14, "p372 Example 6", "122.25/125.75", "122.75/122.75"),
    ("DE1", 7, 9, "p204-205 Exhibits 1 and 3", "Payoffs at Time for T for Two Portfolios", None),
    ("DE2", 7, 10, "p230-231", "as in Equation 7", "as in Equation 10"),
    ("AI1", 8, 2, "p60 Practice Q7", "Assume performance fees and management fees are calculated independently", None),
    ("AI2", 8, 2, "p63 Solution Q7", "0.07638", "625.328"),
    ("AI3", 8, 6, "p171", "A higher coefficient of variation provides greater return", "A lower coefficient of variation provides lower risk"),
    ("PC1", 9, 1, "p29 Example 5 Q2 solution", None, None),
    ("PC2", 9, 6, "p277 Example 4 Q4", "US Treasuries in sterling is 11.0%", "risk on US Treasuries is 4.0%"),
    ("PC3", 9, 4, "p186 Example 10", "expected return of at least 6%", "expected return of at least 5%"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cache = {}
    for eid, vol, lm, loc, old, new in ERRATA:
        if vol not in cache:
            cache[vol] = json.load(open(os.path.join(OUT_DIR, f"items_V{vol}.json"), encoding="utf-8"))["items"]
        hits_old, hits_new = [], []
        for it in cache[vol]:
            blob = norm(plain(" ".join([it["vignette"], it["stem"], it["solution"], *it["options"]])))
            if old and norm(old) in blob:
                hits_old.append(it["ref"])
            if new and norm(new) in blob:
                hits_new.append(it["ref"])
        print(f"{eid:5s} V{vol} LM{lm:<2} {loc:36s} old-in-items={hits_old or '-'} new-in-items={hits_new or '-'}")


if __name__ == "__main__":
    main()
