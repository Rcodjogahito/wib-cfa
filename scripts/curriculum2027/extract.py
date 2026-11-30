"""
Extract every multiple-choice question (A/B/C) of the CFA Level I 2027 ePubs.

Output: data/curriculum2027/items_V{n}.json (git-ignored: curriculum content
is never committed) + data/curriculum2027/images/V{n}/... for figures.

Each item keeps full traceability: volume, learning module (number, code,
title, LOS), block type and title, number in the block, ePub file.

Text format (rendered by src/styles.py rich mode):
  inline math  ⟦ ... ⟧      display math  ⟪ ... ⟫
  (sentinel characters absent from every ePub and from the classic bank, so
  literal brackets/parentheses in the text can never be mistaken for math)
  image        {{IMG:V5/xxx.png|alt text}}
  everything else is GitHub-flavoured Markdown (tables, lists, bold, italics).

Usage: python scripts/curriculum2027/extract.py 1 5 10     (volumes)
"""

from __future__ import annotations

import json
import os
import re
import sys
import zipfile

from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mathml2latex import MML, mathml_to_latex  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EPUB_DIR = r"D:/CLAUDE/Projet CFA/CFA L1_2027/eBook"
OUT_DIR = os.path.join(ROOT, "data", "curriculum2027")
XH = "{http://www.w3.org/1999/xhtml}"

VOLUME_TOPIC = {
    1: "Quantitative Methods", 2: "Economics", 3: "Corporate Finance",
    4: "Financial Statement Analysis", 5: "Equities", 6: "Fixed Income",
    7: "Derivatives", 8: "Alternative Investments", 9: "Portfolio Construction",
    10: "Ethical and Professional Standards",
}


# ── helpers ───────────────────────────────────────────────────────────────────

def local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def cls(el) -> str:
    return el.get("class") or ""


def norm_ws(s: str) -> str:
    return re.sub(r"[ \t\r\n\xa0]+", " ", s)


def md_escape(s: str) -> str:
    """Escape Markdown-active characters in plain text."""
    s = s.replace("\\", "\\\\")
    s = re.sub(r"([*_`\[\]])", r"\\\1", s)
    return s


class Converter:
    """XHTML subtree -> Markdown with ⟦⟧ / ⟪⟫ math and image placeholders."""

    def __init__(self, volume: int, zf: zipfile.ZipFile, base_dir: str):
        self.volume = volume
        self.zf = zf
        self.base_dir = base_dir
        self.images: list[str] = []
        self.flags: set[str] = set()

    # inline ----------------------------------------------------------------
    def inline(self, el) -> str:
        out = [md_escape(norm_ws(el.text or ""))]
        for c in el:
            out.append(self.inline_el(c))
            out.append(md_escape(norm_ws(c.tail or "")))
        return "".join(out)

    def inline_el(self, c) -> str:
        if c.tag == MML + "math":
            tex = mathml_to_latex(c)
            if c.get("display") == "block":
                return "\n\n⟪" + tex + "⟫\n\n"
            return "⟦" + tex + "⟧"
        tag = local(c)
        if tag in ("em", "i"):
            return self._wrap(self.inline(c), "*")
        if tag in ("strong", "b"):
            return self._wrap(self.inline(c), "**")
        if tag in ("sub", "sup"):
            t = norm_ws("".join(c.itertext())).strip()
            if not t:
                return ""
            from mathml2latex import _TEXT_CHAR, _chars
            body = r"\text{" + _chars(t, _TEXT_CHAR) + "}"
            return "⟦" + ("_" if tag == "sub" else "^") + "{" + body + "}⟧"
        if tag == "br":
            return "  \n"
        if tag == "img":
            return self.image(c)
        if tag == "span" and "answer" in cls(c):
            return "\\_\\_\\_\\_\\_\\_" + self.inline(c).replace("\\_", "")[:0]
        if tag in ("p", "div", "ul", "ol", "table", "section", "figure"):
            # block inside inline context (rare): convert as block, keep on its own lines
            return "\n\n" + self.block(c).strip() + "\n\n"
        return self.inline(c)  # span, a, small, abbr, ...

    @staticmethod
    def _wrap(inner: str, mark: str) -> str:
        if not inner.strip():
            return inner
        if "⟦" in inner or "⟪" in inner or "{{IMG:" in inner:
            # emphasis around formulas is cosmetic and breaks Markdown delimiters
            return inner
        # Markdown only closes emphasis after a non-punctuation character: keep edge
        # punctuation/symbols outside the markers ("*t*−2", never "*t−*2").
        core = inner.strip()
        lead = inner[: len(inner) - len(inner.lstrip())]
        trail = inner[len(inner.rstrip()):]
        pre = post = ""
        while core and not core[0].isalnum():
            if core[0] == "\\" and len(core) > 1:      # escaped char: move the pair
                pre, core = pre + core[:2], core[2:]
            else:
                pre, core = pre + core[0], core[1:]
        while core and not core[-1].isalnum():
            if len(core) > 1 and core[-2] == "\\":     # escaped char: move the pair
                core, post = core[:-2], core[-2:] + post
            else:
                core, post = core[:-1], core[-1] + post
        if not core:
            return inner
        return f"{lead}{pre}{mark}{core}{mark}{post}{trail}"

    def image(self, img) -> str:
        src = img.get("src") or ""
        path = os.path.normpath(os.path.join(self.base_dir, src)).replace("\\", "/")
        name = f"V{self.volume}/{os.path.basename(path)}"
        dest = os.path.join(OUT_DIR, "images", name)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not os.path.exists(dest):
            with open(dest, "wb") as f:
                f.write(self.zf.read(path))
        self.images.append(name)
        alt = norm_ws(img.get("alt") or "").replace("|", "/").replace("}", ")").strip()
        return "{{IMG:" + name + "|" + alt + "}}"

    # blocks ----------------------------------------------------------------
    def block(self, el) -> str:
        tag = local(el)
        if tag == "p":
            if "block-equation" in cls(el):
                return self.inline(el).strip() + "\n\n"
            return self.inline(el).strip() + "\n\n"
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            t = self.inline(el).strip()
            return f"**{t}**\n\n" if t else ""
        if tag == "ul":
            return self.list_md(el, ordered=False) + "\n"
        if tag == "ol":
            return self.list_md(el, ordered=True) + "\n"
        if tag == "table":
            return self.table_md(el) + "\n\n"
        if tag == "img":
            return self.image(el) + "\n\n"
        if tag == "figcaption":
            t = norm_ws("".join(self.inline(c) for c in [el])).strip()
            return f"**{t}**\n\n" if t else ""
        if tag in ("details", "summary", "script", "style"):
            return ""   # ePub-only accessibility text ("Expand / Collapse Extended Description")
        if tag in ("div", "section", "figure", "blockquote", "aside", "header", "footer", "span"):
            return self.children_md(el)
        if tag == "math" or el.tag == MML + "math":
            return self.inline_el(el) + "\n\n"
        return self.inline(el).strip() + "\n\n"

    def children_md(self, el) -> str:
        parts = []
        lead = norm_ws(el.text or "").strip()
        if lead:
            parts.append(md_escape(lead) + "\n\n")
        for c in el:
            if not isinstance(c.tag, str):
                continue
            parts.append(self.block(c))
            tail = norm_ws(c.tail or "").strip()
            if tail:
                parts.append(md_escape(tail) + "\n\n")
        return "".join(parts)

    @staticmethod
    def _roman(n: int) -> str:
        vals = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
        out = ""
        for v, s in vals:
            while n >= v:
                out += s
                n -= v
        return out

    def list_md(self, el, ordered: bool) -> str:
        """Lists rendered the way the PDF shows them.

        order -> 1. 2. (Markdown list) | lower-alpha -> a. b. | upper/lower-roman
        -> I. II. / i. ii. | step -> **Label** then text, no number |
        simple -> plain lines | other ul -> bullets."""
        kind = cls(el)
        ltype = el.get("type")
        lines = []
        n = 0
        for li in el:
            if local(li) != "li":
                continue
            n += 1
            if "step" in kind:
                label = next((c for c in li if "step-list-label" in cls(c)), None)
                rest = [c for c in li if c is not label and isinstance(c.tag, str)]
                head = f"**{self.inline(label).strip()}**" if label is not None else ""
                body = tidy("".join(self.block(c) for c in rest))
                lines.append((head + "  \n" + body) if head else body)
                continue
            txt = self.children_md(li) if any(local(c) in ("p", "ul", "ol", "table", "div") for c in li) \
                else self.inline(li)
            txt = re.sub(r"\n{2,}", "\n", txt.strip())
            txt = re.sub(r"^[\u2610\u2022\-\s]+", "", txt)  # LOS checkbox / literal bullets
            if ordered and ("lower-alpha" in kind or ltype == "a"):
                lines.append(f"{chr(96 + n)}. " + txt.replace("\n", "  \n"))
            elif ordered and ("upper-roman" in kind or ltype == "I"):
                lines.append(f"{self._roman(n)}. " + txt.replace("\n", "  \n"))
            elif ordered and ("lower-roman" in kind or ltype == "i"):
                lines.append(f"{self._roman(n).lower()}. " + txt.replace("\n", "  \n"))
            elif ordered:
                lines.append(f"{li.get('value') or n}. " + txt.replace("\n", "\n   "))
            elif "simple" in kind:
                lines.append(txt.replace("\n", "  \n"))
            else:
                lines.append("- " + txt.replace("\n", "\n  "))
        if "step" in kind:
            return "\n\n".join(lines) + "\n"
        if ordered and not ("order" in kind or ltype == "1" or not ltype):
            return "  \n".join(lines) + "\n"       # lettered/roman: hard line breaks
        if not ordered and "simple" in kind:
            return "  \n".join(lines) + "\n"
        return "\n".join(lines) + "\n"

    def table_md(self, table) -> str:
        """HTML table -> Markdown table on a real grid (rowspan/colspan honoured).

        Multi-level headers become "Parent / Child" column labels. A body cell
        spanning several columns or rows is written once (first position) and
        recorded in the item flags ("span_cell: ...") for review: Markdown cannot merge cells."""
        trs = []   # (tr, is_head)
        for section in table:
            stag = local(section)
            if stag == "tr":
                trs.append((section, False))
            elif stag in ("thead", "tbody", "tfoot"):
                trs += [(t, stag == "thead") for t in section if local(t) == "tr"]
        if not trs:
            return ""
        grid: dict = {}          # (row, col) -> (text, is_origin)
        origin_span: dict = {}   # (row, col) -> (rowspan, colspan)
        for r, (tr, _) in enumerate(trs):
            c = 0
            for td in tr:
                if local(td) not in ("td", "th"):
                    continue
                while (r, c) in grid:
                    c += 1
                t = self.children_md(td) if len(td) else md_escape(norm_ws(td.text or ""))
                t = norm_ws(t.replace("\n", " ")).strip().replace("|", "\\|")
                rs = int(td.get("rowspan", "1") or 1)
                cs = int(td.get("colspan", "1") or 1)
                if rs > 1 or cs > 1:
                    self.flags.add("complex_table")
                    origin_span[(r, c)] = (rs, cs)
                for dr in range(rs):
                    for dc in range(cs):
                        # is_origin, except a vertically merged body cell, repeated on every row it
                        # covers (each of those rows belongs to it: "No change" scenario rows)
                        grid[(r + dr, c + dc)] = (t, dc == 0 and (dr == 0 or not trs[r][1]))
                c += cs
        n_rows = max(r for r, _ in grid) + 1
        width = max(c for _, c in grid) + 1
        head_rows = 0
        while head_rows < len(trs) and trs[head_rows][1]:
            head_rows += 1
        # source quirk: a data row marked up as <thead> (e.g. "Cash & ST investments | 75 | 98 | 60"
        # continuing a split table). A header whose value cells are all numbers is data.
        num = re.compile(r"^[\-−–(]?[\d.,]+%?\)?$")
        if head_rows:
            vals = [grid.get((r, c), ("", True))[0] for r in range(head_rows) for c in range(1, width)]
            vals = [v for v in vals if v]
            if vals and all(num.match(v.replace("\\", "")) for v in vals):
                head_rows = 0

        def cell(r, c, head=False):
            t, is_origin = grid.get((r, c), ("", True))
            return t if (is_origin or head) else ""

        if head_rows == 0:
            header = [" "] * width
            body_start = 0
        else:
            header = []
            for c in range(width):
                parts = []
                for r in range(head_rows):
                    t = cell(r, c, head=True)
                    if t and (not parts or parts[-1] != t):
                        parts.append(t)
                header.append(" / ".join(parts))
            body_start = head_rows
        for (r, c), (rs, cs) in origin_span.items():
            if r >= body_start:
                self.flags.add(f"span_cell: row {r - body_start + 1} col {c + 1} spans {rs}x{cs}: "
                               f"{grid[(r, c)][0][:40]}")
        out = ["| " + " | ".join(h or " " for h in header) + " |",
               "| " + " | ".join("---" for _ in header) + " |"]
        for r in range(body_start, n_rows):
            out.append("| " + " | ".join(cell(r, c) for c in range(width)) + " |")
        return "\n".join(out)


_ADJ_SAME = re.compile("⟦([_^])\\{([^⟧]*?)\\}⟧⟦\\1\\{([^⟧]*?)\\}⟧")
_ADJ_MIXED = re.compile("⟦([_^])\\{([^⟧]*?)\\}⟧⟦([_^])\\{([^⟧]*?)\\}⟧")


def tidy(md: str) -> str:
    # consecutive HTML <sub>/<sup>: P<sub>t</sub><sub>+5</sub> -> P_{t+5};
    # s<sub>semi</sub><sup>2</sup> -> s_{semi}^{2}
    while True:
        merged = _ADJ_SAME.sub(lambda m: "⟦" + m.group(1) + "{" + m.group(2) + m.group(3) + "}⟧", md)
        merged = _ADJ_MIXED.sub(lambda m: "⟦" + m.group(1) + "{" + m.group(2) + "}" + m.group(3) + "{"
                                + m.group(4) + "}⟧" if m.group(1) != m.group(3) else m.group(0), merged)
        if merged == md:
            break
        md = merged
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


# ── answer detection ──────────────────────────────────────────────────────────

_ANSWER_PATTERNS = [
    r"\bthe correct (?:response|answer|choice) is\s*(?:choice\s*)?\(?([ABC])\b",
    r"\b(?:choice|answer|option)\s*([ABC])\s*is (?:the )?correct\b",
    r"^\W*([ABC])\s*is (?:the )?correct\b",
    r"^\W*([ABC])\s*is the (?:correct|best) (?:answer|response|choice)\b",
    r"^\W*([ABC])\s*is (?:correct|accurate|right)\b",
    r"\bcorrect (?:answer|response|choice)\s*(?:is|:)\s*\(?([ABC])\b",
    # questions asking for the false statement: "C is the false statement."
    r"^\W*([ABC])\s*is the (?:false|incorrect|inaccurate) statement\b",
]


def detect_answer(solution_md: str):
    """Return (letter, evidence, all_letters_found). Strict patterns only."""
    plain = re.sub(r"⟦.*?⟧|⟪.*?⟫", " ", solution_md, flags=re.S)
    plain = re.sub(r"[*_\\]", "", plain)
    found = []
    for line in [plain] + plain.split("\n"):
        for pat in _ANSWER_PATTERNS:
            for m in re.finditer(pat, line, flags=re.I | re.M):
                found.append((m.group(1).upper(), norm_ws(line[max(0, m.start() - 10): m.end() + 30])))
    letters = sorted({f[0] for f in found})
    if not found:
        return None, "", letters
    return found[0][0], found[0][1], letters


# ── module / block parsing ───────────────────────────────────────────────────

def parse_xhtml(zf, name):
    return etree.fromstring(zf.read(name))


def text_of(el) -> str:
    return norm_ws("".join(el.itertext())).strip()


def classify_block(title: str) -> str:
    t = title.lower()
    if t.startswith("pre-test") or t.startswith("pretest"):
        return "pre_test"
    if "self-assessment" in t:
        return "self_assessment"
    if t.startswith("question set"):
        return "question_set"
    if t.startswith("knowledge check"):
        return "knowledge_check"
    return "knowledge_check"   # other titled exercise boxes (e.g. "Ratio Analysis")


_LABEL_RE = re.compile(r"^\s*(?:\*\*)?(?:Solution|Answer)s?\s*:?\s*(?:\*\*)?\s*:?\s*", re.I)


def strip_solution_label(md: str) -> str:
    """Drop the leading "Solution"/"Answer" label, colon inside or outside the bold
    ("**Solution:**", "**Solution**:", "**Answer**:")."""
    out = _LABEL_RE.sub("", md, count=1)
    return out.lstrip()


def split_item(li, conv: Converter):
    """li (or section) containing stem ... <ol type=A> ... [solution section]."""
    opts_el = None
    stem_parts, sol_parts = [], []
    after = False
    for c in li:
        if not isinstance(c.tag, str):
            continue
        if local(c) == "ol" and (c.get("type") == "A" or "upper-alpha" in cls(c)) and opts_el is None:
            opts_el = c
            after = True
            continue
        if after:
            sol_parts.append(c)
        else:
            stem_parts.append(c)
    if opts_el is None:
        return None
    lead = norm_ws(li.text or "").strip()
    stem = (md_escape(lead) + "\n\n" if lead else "") + "".join(conv.block(c) for c in stem_parts)
    options = []
    for o in opts_el:
        if local(o) != "li":
            continue
        t = conv.children_md(o) if len(o) else md_escape(norm_ws(o.text or ""))
        options.append(tidy(t))
    solution = "".join(conv.block(c) for c in sol_parts)
    solution = strip_solution_label(tidy(solution))
    return tidy(stem), options, tidy(solution)


def is_options(c) -> bool:
    return local(c) == "ol" and (c.get("type") == "A" or "upper-alpha" in cls(c))


def is_solution(c) -> bool:
    if local(c) != "section":
        return False
    first = next((x for x in c if isinstance(x.tag, str)), None)
    return first is not None and text_of(first).lower().startswith("solution")


_QUESTION_END = re.compile(r"(\?|:|closest to|most likely|least likely|best|most accurate)\W*$", re.I)


def flat_items(container, conv: Converter):
    """Split a container holding [context] (stem options solution)+ as siblings.

    Returns (context_md, [(stem_md, options, solution_md), ...]). For the first
    question the stem is the trailing run of blocks that starts at its question
    sentence; earlier blocks are the shared context (vignette)."""
    def flatten(el):
        out = []
        for c in el:
            if not isinstance(c.tag, str):
                continue
            if (local(c) in ("section", "div") and not is_solution(c)
                    and any(is_options(x) for x in c.iterdescendants())):
                out.extend(flatten(c))   # options nested deeper: open the container
            else:
                out.append(c)
        return out

    kids = flatten(container)
    idx_opts = [i for i, c in enumerate(kids) if is_options(c)]
    if not idx_opts:
        return "", []
    out, context = [], ""
    prev_end = 0
    for qn, oi in enumerate(idx_opts):
        before = kids[prev_end:oi]
        if qn == 0:
            # question sentence = last paragraph that reads like a question
            start = None
            for j in range(len(before) - 1, -1, -1):
                if local(before[j]) == "p" and _QUESTION_END.search(text_of(before[j])):
                    start = j
                    break
            if start is None:
                start = max(len(before) - 1, 0)
            context = "".join(conv.block(c) for c in before[:start])
            stem_blocks = before[start:]
        else:
            stem_blocks = before
        j = oi + 1
        sol_blocks = []
        while j < len(kids) and not is_options(kids[j]) and (is_solution(kids[j]) or not sol_blocks):
            if is_solution(kids[j]):
                sol_blocks.append(kids[j])
                j += 1
            else:
                break
        options = [tidy(conv.children_md(o) if len(o) else md_escape(norm_ws(o.text or "")))
                   for o in kids[oi] if local(o) == "li"]
        solution = strip_solution_label(tidy("".join(conv.block(c) for c in sol_blocks)))
        out.append((tidy("".join(conv.block(c) for c in stem_blocks)), options, solution))
        prev_end = j
    return tidy(context), out


VIGNETTE_RE = re.compile(r"relates? to (?:questions?|items?)\s*([\d\s,&and–—\-to]+)", re.I)


def vignette_range(title: str):
    m = VIGNETTE_RE.search(title)
    if not m:
        return None
    nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
    if not nums:
        return None
    s = m.group(1)
    if re.search(r"\d\s*[–—\-]\s*\d|\bto\b", s) and len(nums) == 2:
        return list(range(nums[0], nums[1] + 1))
    return nums


def top_items(root):
    """Top-level numbered items (<li value> of an ol.order with no <li> ancestor).

    Solutions and stems may contain their own numbered lists (calculation
    steps): those must never be taken for question/solution numbers."""
    out = []
    for li in root.iter(XH + "li"):
        par = li.getparent()
        if not (local(par) == "ol" and "order" in cls(par) and li.get("value")):
            continue
        if any(local(a) == "li" for a in li.iterancestors()):
            continue
        out.append(li)
    return out


def extract_volume(vol: int) -> dict:
    path = [os.path.join(EPUB_DIR, f) for f in os.listdir(EPUB_DIR) if f.endswith(f"L1V{vol}.ePub")][0]
    zf = zipfile.ZipFile(path)
    opf_name = [n for n in zf.namelist() if n.endswith(".opf")][0]
    base = os.path.dirname(opf_name)
    opf = zf.read(opf_name).decode("utf-8")
    man = {m.group(1): m.group(2) for m in re.finditer(r'<item[^>]*id="([^"]+)"[^>]*href="([^"]+)"', opf)}
    spine = [man[i] for i in re.findall(r'<itemref[^>]*idref="([^"]+)"', opf)]

    modules, items, issues = [], [], []
    lm_no = 0
    for href in spine:
        m = re.search(r"-L_(CFA\w+?)-L-s01\.xhtml$", href)
        if not m:
            continue
        code = m.group(1)
        if code.startswith("CFAAPP"):
            continue  # appendices: no questions
        lm_no += 1
        lfile = f"{base}/{href}"
        lroot = parse_xhtml(zf, lfile)
        title = text_of(next(lroot.iter(XH + "h1")))
        los = [text_of(li).lstrip("☐ ").strip() for ul in lroot.iter(XH + "ul") for li in ul if local(li) == "li"]
        modules.append({"volume": vol, "lm": lm_no, "code": code, "title": title, "los": los})
        meta = {"volume": vol, "topic": VOLUME_TOPIC[vol], "lm": lm_no, "lm_code": code,
                "lm_title": title, "los": los}

        # body (pre-tests, knowledge checks, question sets, self-assessments)
        rfile = next((f"{base}/{h}" for h in spine if h.endswith(f"-R_{code}.xhtml")), None)
        if rfile:
            rroot = parse_xhtml(zf, rfile)
            counters = {}
            for fig in rroot.iter(XH + "figure"):
                fcls = cls(fig).split()
                if "exercise" in fcls:
                    cap = next((h for h in fig.iter() if "exercise-title" in cls(h)), None)
                    btitle = text_of(cap) if cap is not None else ""
                    btype = classify_block(btitle)
                elif "case-study" in fcls:
                    cap = next((h for h in fig.iter() if "case-study-title" in cls(h)), None)
                    btitle = text_of(cap) if cap is not None else "Case Study"
                    btype = "case_study"
                elif ("example" in fcls or "shaded" in fcls) and any(is_options(o) for o in fig.iter(XH + "ol")):
                    # worked examples / shaded boxes holding official A/B/C questions with solutions
                    cap = next((h for h in fig.iter() if "title" in cls(h) or "caption" in cls(h)), None)
                    btitle = text_of(cap) if cap is not None else "Example"
                    btype = "example"
                else:
                    continue
                # container of the questions: the figure itself when the options are its
                # direct children (shaded boxes), else its first section
                sec = fig if any(is_options(c) for c in fig) else next((c for c in fig if local(c) == "section"), fig)
                conv = Converter(vol, zf, os.path.dirname(rfile))
                lists = [ol for ol in sec.iter(XH + "ol") if ol.get("type") == "1" or "order" in cls(ol)]
                lists = [ol for ol in lists if not any(a is not ol and local(a) == "ol" and
                                                       (a.get("type") == "1" or "order" in cls(a))
                                                       for a in ol.iterancestors())]
                # numbered lists of questions whose <li> hold the options
                lists = [ol for ol in lists if any(is_options(x) for li in ol for x in li)]
                parsed = []   # (num, context, stem, options, solution)
                if lists:
                    context = ""
                    for c in sec:
                        if c is lists[0] or lists[0] in c.iterdescendants():
                            break
                        if not isinstance(c.tag, str):
                            continue
                        # other questions of the block (open questions with their own
                        # solution) are not shared context
                        if (local(c) == "ol" and ("order" in cls(c) or c.get("type") == "1")) or \
                                is_solution(c) or any(is_solution(d) for d in c.iterdescendants()):
                            continue
                        context += conv.block(c)
                    for ol in lists:
                        for i, li in enumerate(x for x in ol if local(x) == "li"):
                            conv.images, conv.flags = [], set()
                            res = split_item(li, conv)
                            if res is None:
                                continue  # open question (no A/B/C): not a MCQ
                            parsed.append((int(li.get("value") or i + 1), tidy(context), *res,
                                           list(conv.images), sorted(conv.flags)))
                else:
                    conv.images, conv.flags = [], set()
                    context, flat = flat_items(sec, conv)
                    for i, (stem, options, solution) in enumerate(flat):
                        parsed.append((i + 1, context, stem, options, solution,
                                       list(conv.images), sorted(conv.flags)))
                for num, context, stem, options, solution, imgs, flags in parsed:
                    key = (btype, btitle)
                    counters[key] = counters.get(key, 0) + 1
                    letter, evidence, letters = detect_answer(solution)
                    items.append({**meta, "item_type": btype, "block_title": btitle,
                                  "number": num, "seq": counters[key],
                                  "vignette": tidy(context), "stem": stem, "options": options,
                                  "solution": solution, "answer": letter, "answer_evidence": evidence,
                                  "answer_letters_found": letters, "images": imgs,
                                  "flags": flags, "source_file": rfile})

        # practice problems + solutions
        qfile = f"{base}/{code}-eorq-q.xhtml"
        afile = f"{base}/{code}-eorq-a.xhtml"
        if qfile in zf.namelist():
            qroot, aroot = parse_xhtml(zf, qfile), parse_xhtml(zf, afile)
            conv = Converter(vol, zf, os.path.dirname(qfile))
            vignettes = {}
            for sec in qroot.iter(XH + "section"):
                h = next((x for x in sec if local(x) in ("h2", "h3")), None)
                if h is None:
                    continue
                rng = vignette_range(text_of(h))
                if rng:
                    conv.images, conv.flags = [], set()
                    # the vignette text only: question lists placed inside the section are excluded
                    body = "".join(conv.block(c) for c in sec
                                   if c is not h and isinstance(c.tag, str)
                                   and not (local(c) == "ol" and any(is_options(x) for li in c for x in li)))
                    for n in rng:
                        vignettes[n] = (tidy(body), list(conv.images), sorted(conv.flags), text_of(h))
            sols = {}
            for li in top_items(aroot):
                num = int(li.get("value"))
                if num in sols:
                    issues.append(f"V{vol} LM{lm_no}: duplicate solution number {num}")
                sc = Converter(vol, zf, os.path.dirname(afile))
                sols[num] = (strip_solution_label(tidy(sc.children_md(li))), sc.images)
            q_items = []
            for li in top_items(qroot):
                if any(is_options(x) for x in li):
                    q_items.append(li)
                elif local(li.getparent().getparent()) == "section" and \
                        "backmatter" in (li.getparent().getparent().get("{http://www.idpf.org/2007/ops}type") or ""):
                    issues.append(f"V{vol} LM{lm_no} practice {li.get('value')}: open question (no A/B/C), skipped")
                # else: numbered list inside a vignette text (calculation steps), not a question
            q_nums = [int(li.get("value")) for li in q_items]
            if len(set(q_nums)) != len(q_nums):
                issues.append(f"V{vol} LM{lm_no}: duplicate practice numbers {q_nums}")
            open_nums = {int(x) for x in re.findall(rf"V{vol} LM{lm_no} practice (\d+): open question", " ".join(issues))}
            if set(q_nums) - set(sols):
                issues.append(f"V{vol} LM{lm_no}: practice without solution {sorted(set(q_nums) - set(sols))}")
            if set(sols) - set(q_nums) - open_nums:
                issues.append(f"V{vol} LM{lm_no}: solutions without question {sorted(set(sols) - set(q_nums) - open_nums)}")
            for li in q_items:
                num = int(li.get("value"))
                conv.images, conv.flags = [], set()
                res = split_item(li, conv)
                if res is None:
                    issues.append(f"V{vol} LM{lm_no} practice {num}: no A/B/C options")
                    continue
                stem, options, inline_sol = res
                sol, sol_imgs = sols.get(num, ("", []))
                if not sol:
                    issues.append(f"V{vol} LM{lm_no} practice {num}: solution missing")
                vg = vignettes.get(num)
                letter, evidence, letters = detect_answer(sol)
                items.append({**meta, "item_type": "practice", "block_title": "Practice Problems",
                              "number": num, "seq": num,
                              "vignette": vg[0] if vg else "", "vignette_title": vg[3] if vg else "",
                              "stem": stem, "options": options, "solution": sol, "answer": letter,
                              "answer_evidence": evidence, "answer_letters_found": letters,
                              "images": list(conv.images) + (vg[1] if vg else []) + sol_imgs,
                              "flags": sorted(set(conv.flags) | set(vg[2] if vg else [])),
                              "source_file": qfile})

    # stable reference per item
    type_code = {"pre_test": "PT", "knowledge_check": "KC", "question_set": "QS",
                 "self_assessment": "SA", "practice": "PP", "case_study": "CS", "example": "EX"}
    seen = {}
    for it in items:
        # images actually referenced by this item's own texts
        blob = " ".join([it["vignette"], it["stem"], it["solution"], *it["options"]])
        it["images"] = sorted(set(re.findall(r"\{\{IMG:([^|}]+)", blob)))
        base_ref = f"V{it['volume']:02d}-LM{it['lm']:02d}-{type_code[it['item_type']]}"
        seen[base_ref] = seen.get(base_ref, 0) + 1
        it["ref"] = f"{base_ref}-{seen[base_ref]:03d}"
    return {"volume": vol, "topic": VOLUME_TOPIC[vol], "modules": modules, "items": items, "issues": issues}


def main(vols):
    os.makedirs(OUT_DIR, exist_ok=True)
    for v in vols:
        data = extract_volume(v)
        with open(os.path.join(OUT_DIR, f"items_V{v}.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        n = len(data["items"])
        by_type = {}
        for it in data["items"]:
            by_type[it["item_type"]] = by_type.get(it["item_type"], 0) + 1
        no_ans = sum(1 for it in data["items"] if not it["answer"])
        multi = sum(1 for it in data["items"] if len(it["answer_letters_found"]) > 1)
        bad_opts = sum(1 for it in data["items"] if len(it["options"]) != 3)
        print(f"V{v} {data['topic']}: {len(data['modules'])} LM, {n} MCQ {by_type} | "
              f"no answer {no_ans} | several letters {multi} | options!=3 {bad_opts} | issues {len(data['issues'])}")
        for i in data["issues"][:10]:
            print("   ", i)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main([int(x) for x in sys.argv[1:]] or list(range(1, 11)))
