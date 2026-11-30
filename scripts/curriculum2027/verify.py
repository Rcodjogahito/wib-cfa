"""
Independent verification of extracted CFA 2027 items (see extract.py).

Checks every item and writes data/curriculum2027/verify_V{n}.json with, per
item: status ("ok" | "review"), list of findings, PDF page.

  S  structure: stem, 3 distinct non-empty options, solution, single letter
  C  contradiction: the solution calls the chosen letter incorrect
  V  value: the value quoted with the letter matches that option, not another
  P  PDF cross-check: stem, options and solution found in the PDF volume, and
     the letter read in the PDF solution equals the ePub letter; gives the page
  K  every math segment renders with KaTeX (throwOnError)
  M  Markdown sanity: balanced emphasis, no raw HTML, images present on disk
  X  external reference: "Exhibit/Example/Equation N" cited but not included
  D  duplicate of another item (same stem and options)

Usage: python scripts/curriculum2027/verify.py 1 5 10
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile

import fitz  # PyMuPDF

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import OUT_DIR, detect_answer  # noqa: E402

PDF_DIR = r"D:/CLAUDE/Projet CFA/CFA L1_2027/2027 Level 1 Curriculum"
KATEX_DIR = os.environ.get("KATEX_DIR", "")  # folder with node_modules/katex


def norm(s: str) -> str:
    """Letters/digits only, lower case: robust to layout, ligatures, hyphenation."""
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("ﬄ", "ffl")
    s = s.replace("\u00ad", "")
    return re.sub(r"[^a-z0-9]", "", s.lower())


def plain(md: str) -> str:
    """Markdown/LaTeX -> plain text close to the PDF text layer."""
    s = re.sub(r"\{\{IMG:[^}]*\}\}", " ", md)
    s = re.sub(r"⟦(.*?)⟧|⟪(.*?)⟫", lambda m: " " + latex_plain(m.group(1) or m.group(2)) + " ", s, flags=re.S)
    s = re.sub(r"\\([*_`\[\]\\|])", r"\1", s)
    s = s.replace("**", "").replace("*", "")
    return s


def latex_plain(t: str) -> str:
    t = re.sub(r"\\text\{([^}]*)\}", r"\1", t)
    t = re.sub(r"\\[a-zA-Z]+", " ", t)
    return re.sub(r"[{}^_]", "", t)


class PdfIndex:
    def __init__(self, vol: int):
        path = os.path.join(PDF_DIR, f"CFA Program 2027 Level I, Volume {vol} PDF.pdf")
        doc = fitz.open(path)
        raw_pages = [p.get_text() for p in doc]
        self.pages = [self._strip_layout(t) for t in raw_pages]
        self.norm_pages = [norm(t) for t in self.pages]
        self.joined_cells = "".join(norm(self._strip_layout(t, keep_cells=True)) for t in raw_pages)
        self.joined = ""
        self.offsets = []
        for i, t in enumerate(self.norm_pages):
            self.offsets.append(len(self.joined))
            self.joined += t
        # printed page numbers, read in the raw running header (first 4 lines)
        # or, on module-opening pages, in the bottom furniture
        # The offset (pdf index - printed number) is constant within a volume: take
        # the most frequent offset over running headers, apply it to every page.
        from collections import Counter
        offsets = Counter()
        for i, t in enumerate(raw_pages):
            lines = [ln for ln in t.split("\n") if "For candidate use only" not in ln]
            head = [ln for ln in lines[:4] if re.fullmatch(r"\s*\d{1,3}\s*", ln)]
            if head:
                offsets[i - int(head[0])] += 1
        off = offsets.most_common(1)[0][0]
        self.page_offset = off
        self.printed = [i - off if i - off >= 1 else None for i in range(len(raw_pages))]
        # learning module page ranges from the PDF outline (0-based page indices)
        starts = []
        for lvl, title, page in doc.get_toc():
            m = re.match(r"Learning Module (\d+)", title)
            if m:
                starts.append((int(m.group(1)), page - 1))
        self.lm_range = {}
        for k, (lm, s) in enumerate(starts):
            e = starts[k + 1][1] if k + 1 < len(starts) else len(raw_pages)
            self.lm_range[lm] = (self.offsets[s], self.offsets[e] if e < len(self.offsets) else len(self.joined))

    def find(self, text: str, start: int = 0, min_len: int = 40):
        """Position of normalized text (tries several windows). Returns (pos, page_idx) or (None, None)."""
        n = norm(text)
        if len(n) < 12:
            return None, None
        windows = [n[:min_len], n[len(n) // 2: len(n) // 2 + min_len], n[-min_len:]]
        for w in windows:
            if len(w) < 12:
                continue
            pos = self.joined.find(w, start)
            if pos >= 0:
                return pos, self.page_of(pos)
        return None, None

    _HEADER = re.compile(r"^\s*(\d{1,3}|[ivxlc]{1,6}|Learning Module \d+.*|Practice Problems|Solutions|"
                         r"Glossary|How to Use the CFA Program Curriculum|Appendices.*)\s*$", re.I)

    @classmethod
    def _strip_layout(cls, text: str, keep_cells: bool = False) -> str:
        """Remove page furniture so that text running across pages stays contiguous:
        the copyright footer and the running header / page number block."""
        lines = [ln for ln in text.split("\n") if "For candidate use only" not in ln]
        # bottom furniture of module-opening pages: "1 / L E A R N I N G  M O D U L E / 4"
        # and the bottom margin markers of ordinary pages. A table whose last cell ends
        # the page loses that cell here: table rows are also searched in `joined_cells`.
        while lines and ((keep_cells is False and re.fullmatch(r"\s*\d{1,3}\s*", lines[-1]))
                         or not lines[-1].strip()
                         or re.fullmatch(r"\s*L E A R N I N G\s+M O D U L E\s*", lines[-1])):
            lines.pop()
        # running header = up to 3 title lines ended by the page number alone on its line
        for i in range(min(4, len(lines))):
            if re.fullmatch(r"\s*\d{1,3}\s*", lines[i]):
                return "\n".join(lines[i + 1:])
        k = 0
        while k < min(4, len(lines)) and cls._HEADER.match(lines[k]):
            k += 1
        return "\n".join(lines[k:])

    def locate_question(self, stem: str, options: list, lm: int | None = None):
        """Position of the stem occurrence that is followed by its own options.

        Generic stems ("Which statement is most accurate?") occur many times:
        every occurrence is scored by how many of the 3 options follow it, and
        occurrences inside the item's own learning module win."""
        if lm is not None and lm in self.lm_range:
            lo, hi = self.lm_range[lm]
            res = self._locate(stem, options, lo, hi)
            if res[0] is not None and res[2] == len([o for o in options if norm(plain(o))]):
                return res
        return self._locate(stem, options, 0, len(self.joined))

    def _locate(self, stem: str, options: list, lo: int, hi: int):
        n = norm(stem)
        keys = [k for k in (n[-40:], n[:40]) if len(k) >= 12] or ([n] if len(n) >= 4 else [])
        opt_keys = [norm(plain(o))[:60] for o in options if norm(plain(o))]
        best, best_score = None, -1
        for key in keys:
            start = lo
            while True:
                pos = self.joined.find(key, start, hi)
                if pos < 0:
                    break
                zone = self.joined[pos: pos + 8000]
                score = sum(1 for k in opt_keys if k in zone)
                if score > best_score:
                    best, best_score = pos, score
                if best_score == len(opt_keys):
                    return best, self.page_of(best), best_score
                start = pos + 1
        if best is None:
            return None, None, 0
        return best, self.page_of(best), best_score

    def page_of(self, pos: int) -> int:
        lo, hi = 0, len(self.offsets) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.offsets[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo


_PDF_LETTER = [
    r"^(?:solution|answer)*(?:the)?correct(?:response|answer|choice)is(?:choice)?([abc])",
    r"^(?:solution|answer)*(?:choice|answer|option)?([abc])is(?:the)?(?:correct|best)",
    r"^(?:solution|answer)*([abc])isthe(?:false|incorrect|inaccurate)statement",
]


def pdf_letter(pdf: PdfIndex, solution_md: str, after: int):
    """Letter announced at the very start of the solution, read in the PDF.

    The solution's first 40 normalized characters are located in the PDF
    (searching after the stem); the letter is then read from the PDF text at
    that exact position, so a neighbouring question can never be read instead.
    Returns (letter or None, position or None)."""
    parts = re.split(r"⟦.*?⟧|⟪.*?⟫|\{\{IMG:[^}]*\}\}", solution_md, flags=re.S)
    before_math = parts[0]
    n = norm(plain(before_math))
    head = n[:40]
    if len(head) < 15:
        # "B is correct." directly followed by a formula: locate the first long text
        # after the formula, then read the letter announced just before it in the PDF
        nxt = next((norm(plain(p)) for p in parts[1:] if len(norm(plain(p))) >= 20), "")
        if not nxt or len(head) < 6:
            return None, None
        pos = pdf.joined.find(nxt[:30], after)
        if pos < 0:
            return None, None
        window = pdf.joined[max(0, pos - 1500): pos]
        k = window.rfind(head)
        if k < 0:
            return None, None
        seg = window[k: k + 120]
        for pat in _PDF_LETTER:
            m = re.match(pat, seg)
            if m:
                return m.group(1).upper(), pos
        return None, pos
    pos = pdf.joined.find(head, after)
    if pos < 0:
        pos = pdf.joined.find(head)
    if pos < 0:
        return None, None
    seg = pdf.joined[pos: pos + 120]
    for pat in _PDF_LETTER:
        m = re.match(pat, seg)
        if m:
            return m.group(1).upper(), pos
    return None, pos


def katex_check(segments):
    """segments: list of (key, tex). Returns {key: error}."""
    if not KATEX_DIR or not segments:
        return {"__skipped__": "KATEX_DIR not set"} if segments else {}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump([{"k": k, "t": t} for k, t in segments], f)
        inp = f.name
    js = ("const k=require('katex');const fs=require('fs');const a=JSON.parse(fs.readFileSync(process.argv[1],'utf8'));"
          "const o={};for(const s of a){try{k.renderToString(s.t,{throwOnError:true,strict:'ignore'})}"
          "catch(e){o[s.k]=e.message.slice(0,200)}}process.stdout.write(JSON.stringify(o));")
    res = subprocess.run(["node", "-e", js, inp], cwd=KATEX_DIR, capture_output=True, text=True, encoding="utf-8")
    os.unlink(inp)
    if res.returncode:
        raise RuntimeError(res.stderr[:500])
    return json.loads(res.stdout or "{}")


_REF_RE = re.compile(r"\b(Exhibit|Example|Equation|Figure)\s+(\d+)\b")


def verify_volume(vol: int) -> dict:
    data = json.load(open(os.path.join(OUT_DIR, f"items_V{vol}.json"), encoding="utf-8"))
    pdf = PdfIndex(vol)
    from corrections import apply_corrections
    raw_by_ref = {it["ref"]: it for it in data["items"]}
    items, applied = apply_corrections(data["items"])   # checks run on the corrected text,
    results = {}                                       # the PDF fidelity check (T) on the raw text
    math_segments = []
    seen = {}

    for it in items:
        f = []
        ref = it["ref"]
        opts = it["options"]
        if ref in applied:
            letter2, _, _ = detect_answer(it["solution"])
            if letter2 != it["answer"]:
                f.append(f"S: answer letter changed by a correction ({it['answer']} -> {letter2})")
        # S
        if not it["stem"].strip():
            f.append("S: empty stem")
        if len(opts) != 3 or any(not o.strip() for o in opts):
            f.append("S: options are not 3 non-empty strings")
        if len({re.sub(r"\s+", " ", o).strip() for o in opts}) != len(opts):
            f.append("S: duplicate options")
        if not it["solution"].strip():
            f.append("S: empty solution")
        if it["answer"] not in ("A", "B", "C"):
            f.append("S: no answer letter")
        if len(it["answer_letters_found"]) > 1:
            f.append(f"S: several letters announced as correct {it['answer_letters_found']}")
        ans = it["answer"]
        sol_plain = plain(it["solution"])
        # C
        if ans and re.search(rf"\b(?:choice|answer|option|response)?\s*{ans}\s+is\s+(?:incorrect|wrong|not correct)\b",
                             sol_plain, flags=re.I):
            f.append(f"C: solution says {ans} is incorrect")
        # V: "The correct response is A, 7.49%" -> value must sit in option A
        m = re.search(rf"\b{ans}\s*[,:(]\s*([^.;]*?\d[\d.,]*\s*%?)", it["answer_evidence"]) if ans else None
        if m:
            val = norm(m.group(1))
            in_opt = [L for L, o in zip("ABC", opts) if val and val in norm(plain(o))]
            if in_opt and ans not in in_opt:
                f.append(f"V: quoted value '{m.group(1).strip()}' is in option {in_opt}, not {ans}")
        # P: PDF cross-check, on the source text (errata/typo corrections legitimately
        # differ from the PDF; PDF-sourced corrections must match it)
        pi = it if any(c["source"] == "pdf" for c in applied.get(ref, [])) else raw_by_ref[ref]
        p_opts = pi["options"]
        stem_pos, stem_page, _ = pdf.locate_question(plain(pi["stem"]), [plain(o) for o in p_opts], it["lm"])
        if stem_pos is None:
            f.append("P: stem not found in PDF")
        # options: searched right after the stem (a short option like "7.49%"
        # is only meaningful in the neighbourhood of its own question)
        if stem_pos is not None:
            zone = pdf.joined[stem_pos: stem_pos + 8000]
            missing_opts = [L for L, o in zip("ABC", p_opts)
                            if norm(plain(o)) and norm(plain(o))[:60] not in zone]
            if missing_opts:
                f.append(f"P: option(s) {missing_opts} not found after the stem in PDF")
        sol_found = pdf.find(plain(pi["solution"]))[0] is not None
        if not sol_found:
            f.append("P: solution not found in PDF")
        pl, _ = pdf_letter(pdf, pi["solution"], max(0, (stem_pos or 0)))
        if pl is None and it["item_type"] == "practice" and it["lm"] in pdf.lm_range:
            # practice solutions open with their number: "13. C is correct." -> "13ciscorrect"
            lo, hi = pdf.lm_range[it["lm"]]
            found = set(m.group(1) for m in re.finditer(
                rf"(?<!\d){it['number']}(?:thecorrect(?:response|answer)is)?([abc])is(?:the)?correct",
                pdf.joined[lo:hi]))
            found |= set(m.group(1) for m in re.finditer(
                rf"(?<!\d){it['number']}thecorrect(?:response|answer)is([abc])", pdf.joined[lo:hi]))
            if len(found) == 1:
                pl = found.pop().upper()
        if pl is None:
            f.append("P: letter not readable at the start of the PDF solution")
        elif pl != ans:
            f.append(f"P: PDF letter {pl} != ePub letter {ans}")
        # T: full text fidelity -- every text segment (between formulas/images)
        # of every field must exist verbatim (normalized) in the PDF volume
        raw = raw_by_ref[ref]
        corrected_fields = {c["field"] for c in applied.get(ref, [])}
        for field in ("vignette", "stem", "solution", "o0", "o1", "o2"):
            src = raw if field not in corrected_fields else raw  # fidelity of the source text itself
            text = src[field] if not field.startswith("o") else (src["options"][int(field[1])] if int(field[1]) < len(src["options"]) else "")
            if field in corrected_fields and any(c["source"] == "pdf" for c in applied[ref]):
                text = it[field]   # PDF-sourced correction: the corrected text must match the PDF
            for seg in re.split(r"⟦.*?⟧|⟪.*?⟫|\{\{IMG:[^}]*\}\}", text, flags=re.S):
                for part in re.split(r"\n\s*\|.*|\n\s*\n", plain(seg)):   # per paragraph; table rows below
                    n = norm(part)
                    if len(n) >= 25 and n not in pdf.joined:
                        # locate the first divergence for the report
                        k = 25
                        while k < len(n) and n[:k] in pdf.joined:
                            k += 5
                        f.append(f"T: {field} text differs from PDF near '{part.strip()[:80]}' "
                                 f"(diverges after ~{max(k - 5, 0)} chars)")
                        break
        # R: table rows -- the concatenated cells of every body row must exist in the
        # PDF (the PDF text layer reads table rows left to right)
        for field in ("vignette", "stem", "solution"):
            lines = it[field].split("\n")
            prev_cells = None
            for k, line in enumerate(lines):
                if not line.startswith("|"):
                    prev_cells = None
                    continue
                is_header = k + 1 < len(lines) and re.fullmatch(r"\|( *--- *\|)+", lines[k + 1].strip())
                cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
                if is_header or all(set(c) <= set("- ") for c in cells):
                    prev_cells = None if is_header else prev_cells
                    continue
                # values repeated from a vertically merged cell are not in the PDF row
                kept = [c for j, c in enumerate(cells)
                        if not (prev_cells and j < len(prev_cells) and c and c == prev_cells[j])]
                prev_cells = cells
                has_math = any("⟦" in c or "⟪" in c or "{{IMG" in c for c in kept)
                if has_math:  # formulas break the PDF text layer: check plain cells one by one
                    for c in kept:
                        n = norm(plain(c))
                        if "⟦" not in c and "⟪" not in c and len(n) >= 4 and n not in pdf.joined and n not in pdf.joined_cells:
                            f.append(f"R: {field} table cell not found in PDF: {c[:80]}")
                    continue
                n_full = norm(plain(" ".join(cells)))
                n = norm(plain(" ".join(kept)))
                if len(n) >= 6 and not any(x in j for x in (n, n_full) for j in (pdf.joined, pdf.joined_cells)):
                    f.append(f"R: {field} table row not found in PDF: {line[:100]}")
        page_idx = stem_page
        # K: math
        for field in ("vignette", "stem", "solution", "o0", "o1", "o2"):
            text = it[field] if not field.startswith("o") else (opts[int(field[1])] if int(field[1]) < len(opts) else "")
            for i, mm in enumerate(re.finditer(r"⟦(.*?)⟧|⟪(.*?)⟫", text, flags=re.S)):
                math_segments.append((f"{ref}|{field}|{i}", mm.group(1) or mm.group(2)))
        # M: markdown
        for field in ("vignette", "stem", "solution"):
            t = re.sub(r"⟦.*?⟧|⟪.*?⟫", "", it[field], flags=re.S)
            t = t.replace("\\*", "")
            if t.count("**") % 2:
                f.append(f"M: unbalanced ** in {field}")
            if re.search(r"<\s*/?\s*(p|div|span|table|td|tr|li|ol|ul|em|strong|sub|sup)\b", t):
                f.append(f"M: raw HTML in {field}")
        for img in it["images"]:
            if not os.path.exists(os.path.join(OUT_DIR, "images", img)):
                f.append(f"M: image file missing {img}")
        # X: external references
        own = it["vignette"] + "\n" + it["stem"]
        for kind, num in set(_REF_RE.findall(plain(own))):
            if not re.search(rf"\*\*{kind}\s+{num}\b|{kind}\s+{num}\s*:", own):
                f.append(f"X: refers to {kind} {num} not included in the question")
        # D: duplicates
        key = norm(plain(it["stem"])) + "|" + "|".join(norm(plain(o)) for o in opts)
        if key in seen:
            f.append(f"D: duplicate of {seen[key]}")
        else:
            seen[key] = ref
        results[ref] = {"findings": f, "pdf_page_index": page_idx,
                        "pdf_page_printed": pdf.printed[page_idx] if page_idx is not None else None,
                        "corrections": applied.get(ref, [])}

    errors = katex_check(math_segments)
    for k, e in errors.items():
        if k == "__skipped__":
            for r in results.values():
                r["findings"].append("K: KaTeX check skipped (set KATEX_DIR)")
            break
        results[k.split("|")[0]]["findings"].append(f"K: KaTeX error in {k.split('|')[1]}: {e}")

    from corrections import load_accepted_findings, load_excluded_items
    accepted = load_accepted_findings()
    excluded = load_excluded_items()
    for ref, r in results.items():
        acc = [a for a in accepted if a["ref"] == ref]
        r["accepted"] = [f for f in r["findings"] if any(f.startswith(a["check"]) for a in acc)]
        r["findings"] = [f for f in r["findings"] if f not in r["accepted"]]
        if r["accepted"]:
            r["accepted_reason"] = [a["reason"] for a in acc]
        r["status"] = "ok" if not r["findings"] else "review"
        if ref in excluded:
            r["status"] = "excluded"
            r["excluded_reason"] = excluded[ref]
    out = {"volume": vol, "n_items": len(items), "n_math": len(math_segments), "results": results}
    json.dump(out, open(os.path.join(OUT_DIR, f"verify_V{vol}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return out


def main(vols):
    from collections import Counter
    for v in vols:
        out = verify_volume(v)
        c = Counter()
        for r in out["results"].values():
            for fnd in r["findings"]:
                c[fnd.split(":")[0]] += 1
        n_ok = sum(1 for r in out["results"].values() if r["status"] == "ok")
        print(f"V{v}: {out['n_items']} items, {out['n_math']} math segments | ok {n_ok} | review "
              f"{out['n_items'] - n_ok} | findings by check {dict(c)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main([int(x) for x in sys.argv[1:]] or [1, 5, 10])
