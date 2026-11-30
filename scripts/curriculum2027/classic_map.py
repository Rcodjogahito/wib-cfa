"""
Phase 3: map the classic (2025-2026) question bank onto the 2027 curriculum.

Steps (all outputs in data/curriculum2027/, git-ignored):
  corpus    one text per 2027 learning module (109 LMs): title + LOS + reading
            body, WITHOUT any question block (pre-tests, knowledge checks,
            question sets, examples with options, practice problems), so that
            the calibration on official items is not contaminated.
  snapshot  read-only copy of the classic questions from Supabase.
  classify  TF-IDF cosine similarity of every question (stem + options +
            explanation) against the 109 LM texts -> top-3 LMs with scores.
  calibrate accuracy of the classifier on the official 2027 items (their LM is
            known), and on classic items whose subtopic names their reading.

  python scripts/curriculum2027/classic_map.py corpus|snapshot|classify|calibrate
"""

from __future__ import annotations

import json
import os
import re
import sys
import zipfile

from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import EPUB_DIR, OUT_DIR, VOLUME_TOPIC, XH, cls, local, parse_xhtml, text_of  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORPUS = os.path.join(OUT_DIR, "lm_corpus.json")
SNAPSHOT = os.path.join(OUT_DIR, "classic_snapshot.json")
CLASSIFIED = os.path.join(OUT_DIR, "classic_classified.json")

# classic topic label -> 2027 topic
TOPIC_MAP = {
    "Ethics & Professional Standards": "Ethical and Professional Standards",
    "Quantitative Methods": "Quantitative Methods",
    "Economics": "Economics",
    "Financial Statement Analysis": "Financial Statement Analysis",
    "Corporate Issuers": "Corporate Finance",
    "Equity Investments": "Equities",
    "Fixed Income": "Fixed Income",
    "Derivatives": "Derivatives",
    "Alternative Investments": "Alternative Investments",
    "Portfolio Management": "Portfolio Construction",
}
# topics whose 2027 content is officially unchanged (CFA Institute, "Curriculum
# Changes for 2027 CFA Program": only Quant, Equities and Ethics were revised)
UNCHANGED = {"Economics", "Financial Statement Analysis", "Corporate Finance", "Fixed Income",
             "Derivatives", "Alternative Investments", "Portfolio Construction"}

QUESTION_FIGURE = ("exercise", "case-study")


def _body_text(root) -> str:
    """Reading text without question blocks."""
    for fig in list(root.iter(XH + "figure")):
        c = cls(fig).split()
        has_opts = any("options" in cls(d) or (local(d) == "ol" and "upper-alpha" in cls(d)) for d in fig.iter())
        if any(k in c for k in QUESTION_FIGURE) or has_opts:
            fig.getparent().remove(fig)
    for tag in ("script", "style", "details"):
        for el in list(root.iter(XH + tag)):
            el.getparent().remove(el)
    body = next(root.iter(XH + "body"))
    return re.sub(r"\s+", " ", " ".join(body.itertext()))


def build_corpus():
    out = []
    for vol in range(1, 11):
        path = [os.path.join(EPUB_DIR, f) for f in os.listdir(EPUB_DIR) if f.endswith(f"L1V{vol}.ePub")][0]
        zf = zipfile.ZipFile(path)
        opf_name = [n for n in zf.namelist() if n.endswith(".opf")][0]
        base = os.path.dirname(opf_name)
        opf = zf.read(opf_name).decode("utf-8")
        man = {m.group(1): m.group(2) for m in re.finditer(r'<item[^>]*id="([^"]+)"[^>]*href="([^"]+)"', opf)}
        spine = [man[i] for i in re.findall(r'<itemref[^>]*idref="([^"]+)"', opf)]
        lm = 0
        for href in spine:
            m = re.search(r"-L_(CFA\w+?)-L-s01\.xhtml$", href)
            if not m or m.group(1).startswith("CFAAPP"):
                continue
            lm += 1
            code = m.group(1)
            lroot = parse_xhtml(zf, f"{base}/{href}")
            title = text_of(next(lroot.iter(XH + "h1")))
            los = [text_of(li).lstrip("☐ ").strip() for ul in lroot.iter(XH + "ul") for li in ul if local(li) == "li"]
            rfile = next((f"{base}/{h}" for h in spine if h.endswith(f"-R_{code}.xhtml")), None)
            body = _body_text(parse_xhtml(zf, rfile)) if rfile else ""
            out.append({"volume": vol, "topic": VOLUME_TOPIC[vol], "lm": lm, "code": code, "title": title,
                        "los": los, "text": body})
    json.dump(out, open(CORPUS, "w", encoding="utf-8"), ensure_ascii=False)
    print(len(out), "learning modules,", sum(len(x["text"].split()) for x in out), "words")


def snapshot():
    import tomllib

    from supabase import create_client
    sec = tomllib.load(open(os.path.join(ROOT, ".streamlit", "secrets.toml"), "rb"))["supabase"]
    sb = create_client(sec["SUPABASE_URL"], sec["SUPABASE_SERVICE_KEY"])
    rows, start = [], 0
    while True:
        r = sb.table("questions").select("*").eq("universe", "classic").order("id").range(start, start + 999).execute().data
        rows += r
        if len(r) < 1000:
            break
        start += 1000
    json.dump(rows, open(SNAPSHOT, "w", encoding="utf-8"), ensure_ascii=False)
    print(len(rows), "classic questions saved")


def _qtext(q) -> str:
    parts = [q.get("question_en") or "", q.get("option_a") or "", q.get("option_b") or "",
             q.get("option_c") or "", q.get("explanation_en") or ""]
    t = " ".join(parts)
    t = re.sub(r"[⟦⟧⟪⟫]|\{\{IMG:[^}]*\}\}|⟬/?V⟭", " ", t)
    return t


_STOP_EXTRA = ["correct", "incorrect", "answer", "following", "likely", "closest", "best", "least",
               "accurate", "statement", "question", "option", "choice", "because", "therefore"]


def _vectorizer():
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
    return TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, max_df=0.5,
                           stop_words=list(ENGLISH_STOP_WORDS.union(_STOP_EXTRA)),
                           token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z\-]{2,}\b")


def _model():
    corpus = json.load(open(CORPUS, encoding="utf-8"))
    docs = [" ".join([c["title"]] * 3 + c["los"] * 2 + [c["text"]]) for c in corpus]
    vec = _vectorizer().fit(docs)
    return corpus, vec, vec.transform(docs)


def rank(texts, corpus, vec, M, k=3):
    from sklearn.metrics.pairwise import cosine_similarity
    S = cosine_similarity(vec.transform(texts), M)
    out = []
    for row in S:
        idx = row.argsort()[::-1][:k]
        best = {}
        for i, s in enumerate(row):
            t = corpus[i]["topic"]
            best[t] = max(best.get(t, 0.0), round(float(s), 4))
        out.append({"top": [(corpus[i]["topic"], corpus[i]["lm"], round(float(row[i]), 4)) for i in idx],
                    "topic_best": best})
    return out


def topic_margin(r, topic):
    """best score of `topic` minus best score of any other topic (negative: another topic wins)"""
    others = [s for t, s in r["topic_best"].items() if t != topic]
    return r["topic_best"][topic] - max(others)


def calibrate():
    corpus, vec, M = _model()
    items = []
    for v in range(1, 11):
        for it in json.load(open(os.path.join(OUT_DIR, f"items_V{v}.json"), encoding="utf-8"))["items"]:
            if it["item_type"] == "example":
                continue
            items.append(it)
    texts = [_qtext({"question_en": it["vignette"] + " " + it["stem"], "option_a": " ".join(it["options"]),
                     "explanation_en": it["solution"]}) for it in items]
    res = rank(texts, corpus, vec, M)
    top_ok = sum(r["top"][0][0] == VOLUME_TOPIC[it["volume"]] for r, it in zip(res, items))
    lm_ok = sum((r["top"][0][0], r["top"][0][1]) == (VOLUME_TOPIC[it["volume"]], it["lm"]) for r, it in zip(res, items))
    lm3 = sum((VOLUME_TOPIC[it["volume"]], it["lm"]) in [(t, l) for t, l, _ in r["top"]] for r, it in zip(res, items))
    n = len(items)
    print(f"official items (non-example) n={n}: topic top1 {top_ok/n:.1%}  LM top1 {lm_ok/n:.1%}  LM in top3 {lm3/n:.1%}")
    # topic decided by the topic margin of the predicted topic
    for lo, hi in ((0, .01), (.01, .02), (.02, .03), (.03, .05), (.05, .1), (.1, 1)):
        sel = [(r, it) for r, it in zip(res, items) if lo <= topic_margin(r, r["top"][0][0]) < hi]
        if sel:
            ok = sum(r["top"][0][0] == VOLUME_TOPIC[it["volume"]] for r, it in sel)
            print(f"   topic margin [{lo},{hi}) n={len(sel)} topic acc {ok/len(sel):.1%}")
    # per true topic: share of items whose own topic wins with margin >= 0.02
    for T in sorted(set(VOLUME_TOPIC.values())):
        sel = [r for r, it in zip(res, items) if VOLUME_TOPIC[it["volume"]] == T]
        print(f"   {T:36s} n={len(sel):4d} own topic wins: {sum(topic_margin(r, T) > 0 for r in sel)/len(sel):.1%}")


def classify():
    corpus, vec, M = _model()
    rows = json.load(open(SNAPSHOT, encoding="utf-8"))
    res = rank([_qtext(q) for q in rows], corpus, vec, M, k=8)
    out = []
    for q, r in zip(rows, res):
        out.append({"id": q["id"], "label_topic": q["topic"], "label_topic_2027": TOPIC_MAP[q["topic"]],
                    "subtopic": q.get("subtopic"), "source": q.get("source"), "top": r["top"],
                    "topic_best": r["topic_best"], "label_margin": round(topic_margin(r, TOPIC_MAP[q["topic"]]), 4)})
    json.dump(out, open(CLASSIFIED, "w", encoding="utf-8"), ensure_ascii=False)
    agree = sum(o["top"][0][0] == o["label_topic_2027"] for o in out)
    print(f"{len(out)} classified; predicted topic == label topic: {agree} ({agree/len(out):.1%})")


# ── decision ──────────────────────────────────────────────────────────────────
DECIDED = os.path.join(OUT_DIR, "classic_decided.json")
STRONG = 0.05   # top1-top2 margin above which the predicted topic is 99.7% right (calibration)

# Ethics: 2026 readings -> 2027 modules (one module per Standard in 2027)
ETHICS_READING = {
    "89": 1, "11.01": 1, "90": 2, "11.02": 2, "91.1": 3, "91.2": 3, "91.3": 4, "91.4": 5, "91.5": 5,
    "91.6": 6, "91.7": 7, "91.8": 8, "91.9": 9, "93": 10, "11.05": 10,
}
STANDARD_LM = {"I": 3, "II": 4, "III": 5, "IV": 6, "V": 7, "VI": 8, "VII": 9}
_STD_RX = re.compile(r"Standard\s+(VII|VI|V|IV|III|II|I)\s*\(\s*[A-E]\s*\)")


# Quant / Equities: 2026 reading -> 2027 module(s) whose content covers it
# (checked against the 2027 LM texts and LOS; None = no single target)
REVISED_READING = {
    ("Quantitative Methods", "1"): [1, 2, 3], ("Quantitative Methods", "1.01"): [1, 2, 3],
    ("Quantitative Methods", "2"): [4], ("Quantitative Methods", "1.02"): [4],
    ("Quantitative Methods", "3"): [5], ("Quantitative Methods", "1.03"): [5],
    ("Quantitative Methods", "4"): [6], ("Quantitative Methods", "1.04"): [6],
    ("Quantitative Methods", "5"): [8], ("Quantitative Methods", "1.05"): [8],
    ("Quantitative Methods", "6"): [6, 9], ("Quantitative Methods", "1.06"): [6, 9],
    ("Quantitative Methods", "7"): [7], ("Quantitative Methods", "1.07"): [7],
    ("Quantitative Methods", "8"): [7], ("Quantitative Methods", "1.08"): [7],
    ("Quantitative Methods", "9"): [7], ("Quantitative Methods", "1.09"): [7],
    ("Quantitative Methods", "10"): [10], ("Quantitative Methods", "1.10"): [10],
    ("Quantitative Methods", "11"): [11], ("Quantitative Methods", "1.11"): [11],
    ("Equities", "44"): [1, 2], ("Equities", "6.04"): [1, 2],
    ("Equities", "45"): [10], ("Equities", "6.05"): [10],
    ("Equities", "46"): [9], ("Equities", "6.06"): [9],
    ("Equities", "47"): [8],
    ("Equities", "48"): [5, 6, 7], ("Equities", "6.08"): [5, 6, 7],
}
# 2026 readings largely removed or moved out of their topic in 2027: always reviewed
REVISED_REVIEW = {("Equities", "41"), ("Equities", "6.01"), ("Equities", "42"), ("Equities", "6.02"),
                  ("Equities", "43"), ("Equities", "6.03"), ("Ethical and Professional Standards", "11.04"),
                  ("Ethical and Professional Standards", "11.03"), ("Ethical and Professional Standards", "92")}
# concepts absent from the whole 2027 Level I text (checked by search, variants included)
REMOVED = re.compile(r"harmonic mean|weak[- ]form|semi-?strong|strong[- ]form|call market|"
                     r"execution instruction|validity instruction|Chebyshev|buying on margin|"
                     r"margin (?:purchase|transaction)|leverage ratio of|stop[- ](?:loss )?order|"
                     # found absent during the per-question review (lookup: 0 hits in the 2027 text)
                     r"safety[- ]first|\bRoy'?s\b|Sortino|jackknife|"
                     r"degree of (?:operating|financial|total) leverage|discounted payback|"
                     r"marginal cost of capital|investment opportunity schedule|statutory voting|"
                     r"cumulative voting|Giffen|Veblen|expenditure approach|absorption approach|"
                     r"information cascade|overreaction|size effect|fill[- ]or[- ]kill|Dutch auction|"
                     r"style index|iceberg order|IAS 18|completed[- ]contract|investment propert|"
                     r"core[- ]satellite|shortfall risk|bond[- ]yield[- ]plus|payments?[- ]in[- ]lieu|"
                     r"flotation cost|residual dividend|roll yield|initial margin requirement|"
                     r"maintenance margin requirement|call money rate", re.I)
# present in 2027 only in a narrower form (GIPS: within Standard III(D)): always reviewed
REVIEW_TERMS = re.compile(r"\bGIPS\b|\bcomposites?\b", re.I)


def _norm_title(s: str) -> set:
    s = re.sub(r"^(Reading\s+[\d.]+|\d+\.\d+)\s+", "", s or "")
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in s.split()
            if w not in {"the", "and", "of", "for", "a", "an", "to", "in", "part"}} | \
           ({"ii"} if re.search(r"\bii\b", s) else set())


def _reading_no(subtopic: str | None) -> str | None:
    m = re.match(r"(?:Reading\s+)?(\d+(?:\.\d+)?)\b", subtopic or "")
    return m.group(1) if m else None


def subtopic_lm(topic27: str, subtopic: str | None, corpus) -> int | None:
    """LM of a classic reading label, by title (unchanged topics) or the Ethics table."""
    if not subtopic or subtopic.startswith("Mock Exam"):
        return None
    if topic27 == "Ethical and Professional Standards":
        m = re.match(r"(?:Reading\s+)?([\d.]+)", subtopic)
        return ETHICS_READING.get(m.group(1)) if m else None
    want = _norm_title(subtopic)
    best, score = None, 0.0
    for c in corpus:
        if c["topic"] != topic27:
            continue
        have = _norm_title(c["title"])
        j = len(want & have) / max(1, len(want | have))
        if j > score:
            best, score = c["lm"], j
    return best if score >= 0.6 else None


def decide():
    corpus = json.load(open(CORPUS, encoding="utf-8"))
    rows = {q["id"]: q for q in json.load(open(SNAPSHOT, encoding="utf-8"))}
    out = []
    for o in json.load(open(CLASSIFIED, encoding="utf-8")):
        q = rows[o["id"]]
        t27 = o["label_topic_2027"]
        top = o["top"]
        margin = o["label_margin"]   # best score of the label topic minus best of any other topic
        sub_lm = subtopic_lm(t27, o["subtopic"], corpus)
        std = {STANDARD_LM[m] for m in _STD_RX.findall((q.get("explanation_en") or "") + " " + (q.get("question_en") or ""))}
        d = {"id": o["id"], "label_topic": o["label_topic"], "topic": t27, "subtopic": o["subtopic"],
             "source": o["source"], "top": top, "margin": round(margin, 4), "sub_lm": sub_lm,
             "std_lm": sorted(std)}
        text_all = " ".join(q.get(k) or "" for k in ("question_en", "option_a", "option_b", "option_c", "explanation_en"))
        removed_any = REMOVED.search(text_all)
        if t27 in UNCHANGED and removed_any:
            # the bank is older than the 2026 curriculum: some items test concepts no longer taught
            d.update(tier="R", why=f"mentions '{removed_any.group(0)}', absent from the 2027 text")
        elif t27 in UNCHANGED:
            if sub_lm and margin > -STRONG:
                d.update(tier="A", lm=sub_lm, why="reading label (title-matched), not contradicted by the classifier")
            elif sub_lm:
                d.update(tier="R", why="reading label contradicted by a strong classifier prediction")
            elif margin >= STRONG:
                d.update(tier="B", lm=None, lm_guess=top[0][1], why="no reading label; label topic wins by a strong margin")
            else:
                d.update(tier="R", why="no reading label; classifier disagrees or weak")
        else:
            text = " ".join(q.get(k) or "" for k in ("question_en", "option_a", "option_b", "option_c", "explanation_en"))
            rno = _reading_no(o["subtopic"]) if not (o["subtopic"] or "").startswith("Mock") else None
            removed = REMOVED.search(text)
            review_term = REVIEW_TERMS.search(text)
            if removed:
                d.update(tier="R", why=f"mentions '{removed.group(0)}', absent from the 2027 text")
            elif review_term:
                d.update(tier="R", why=f"mentions '{review_term.group(0)}', narrower in 2027")
            elif rno and (t27, rno) in REVISED_REVIEW:
                d.update(tier="R", why="2026 reading removed or moved in 2027")
            elif t27 == "Ethical and Professional Standards":
                lm = sub_lm or (next(iter(std)) if len(std) == 1 else None)
                if sub_lm and std and sub_lm not in std and sub_lm not in (1, 2, 10):
                    d.update(tier="R", why="reading label and cited Standard disagree")
                elif (sub_lm and margin > -STRONG) or margin >= STRONG:
                    d.update(tier="A" if sub_lm else "B", lm=lm,
                             why="Ethics: reading label or cited Standard; classifier agrees")
                else:
                    d.update(tier="R", why="Ethics: classifier disagrees or weak")
            else:
                targets = REVISED_READING.get((t27, rno)) if rno else None
                lms_t = [lm for t, lm, _ in top if t == t27]          # label-topic LMs, best first
                hit = next((lm for lm in lms_t if targets and lm in targets), None)
                if targets and margin > -STRONG and lms_t and lms_t[0] in targets:
                    d.update(tier="A", lm=lms_t[0], why="2026 reading maps to the best 2027 module of its topic")
                elif targets and margin > -STRONG and hit:
                    d.update(tier="A", lm=hit, why="2026 reading maps to a top-8 2027 module of its topic")
                elif not rno and margin >= STRONG:
                    d.update(tier="B", lm=None, lm_guess=top[0][1], why="no reading label; classifier agrees, strong margin")
                else:
                    d.update(tier="R", why=f"{t27}: reading/classifier do not agree on a 2027 module")
        out.append(d)
    json.dump(out, open(DECIDED, "w", encoding="utf-8"), ensure_ascii=False)
    import collections
    c = collections.Counter((d["topic"], d["tier"]) for d in out)
    for k in sorted(c):
        print(f"{k[0]:36s} {k[1]} {c[k]}")
    print(collections.Counter(d["tier"] for d in out))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"corpus": build_corpus, "snapshot": snapshot, "classify": classify, "calibrate": calibrate,
     "decide": decide}[sys.argv[1]]()
