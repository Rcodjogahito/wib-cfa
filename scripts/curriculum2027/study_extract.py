"""
Phase 4 source material: everything is taken word for word from the 2027 ePubs.

Outputs (git-ignored, curriculum content is never committed), in data/curriculum2027/study/:
  lm_md/V01_LM01.md     body of each learning module as Markdown (⟦⟧/⟪⟫ math, tables, images),
                        exercise boxes and case-study question blocks removed, worked examples kept
  modules.json          one entry per LM: volume, topic, lm, code, title, LOS (module + per section),
                        section titles
  glossary.json         official glossary of each volume: term, definition (Markdown), anchor id,
                        LMs whose text links to the term (first = where it is introduced)
  formulas.json         every display equation of the module text: LaTeX, official label
                        ("Equation 3") if any, section, the sentence that introduces it, whether it
                        sits inside a worked example

  python scripts/curriculum2027/study_extract.py          (all 10 volumes)
  python scripts/curriculum2027/study_extract.py 1 5      (some volumes)
"""

from __future__ import annotations

import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import copy  # noqa: E402

from extract import (EPUB_DIR, MML, OUT_DIR, VOLUME_TOPIC, XH, Converter, cls, is_options,  # noqa: E402
                     is_solution, local, norm_ws, parse_xhtml, text_of, tidy)
from mathml2latex import mathml_to_latex  # noqa: E402

STUDY_DIR = os.path.join(OUT_DIR, "study")


def _is_question_box(el) -> bool:
    """Exercise boxes (pre-tests, knowledge checks, question sets): their questions are in the
    bank, they are not study text. Case studies are teaching text and are kept (see _case_study)."""
    if local(el) != "figure":
        return False
    return "exercise" in cls(el).split()


def _is_case_study(el) -> bool:
    return local(el) == "figure" and "case-study" in cls(el).split()


def _has_options(node) -> bool:
    return any(is_options(d) for d in node.iter())


def _is_mcq_item(li) -> bool:
    """Outermost list item holding A/B/C options (a multiple-choice question)."""
    return local(li) == "li" and _has_options(li) and not any(
        local(a) == "li" and _has_options(a) for a in li.iterancestors())


def _in_case_mcq(el) -> bool:
    """Element inside a case-study multiple-choice question (removed by _case_study)."""
    anc = list(el.iterancestors())
    if not any(_is_case_study(a) for a in anc):
        return False
    for a in [el] + anc:
        if local(a) == "li" and _has_options(a):
            return True
        if is_options(a):
            return True
        prev = a.getprevious()
        if is_solution(a) and prev is not None and is_options(prev):
            return True
    return False


def _case_study(el):
    """Copy of a case study without its multiple-choice questions, which are already in the
    question bank: each numbered item holding A/B/C options is removed with its solution, as is a
    flat "options + solution" pair. Open questions with their worked solutions are teaching text
    and stay."""
    el = copy.deepcopy(el)
    for li in [x for x in el.iter(XH + "li") if _is_mcq_item(x)]:
        if li.getparent() is not None:
            li.getparent().remove(li)
    for opts in [o for o in el.iter(XH + "ol") if is_options(o)]:
        par = opts.getparent()
        if par is None:
            continue
        nxt = opts.getnext()
        if nxt is not None and is_solution(nxt):
            par.remove(nxt)
        par.remove(opts)
    for ol in [o for o in el.iter(XH + "ol") if not any(local(c) == "li" for c in o)]:
        if ol.getparent() is not None:
            ol.getparent().remove(ol)
    return el


def _los_of(section) -> list[str]:
    return [text_of(li).lstrip("☐ ").strip() for ul in section.iter(XH + "ul") for li in ul if local(li) == "li"]


def module_markdown(conv: Converter, root) -> tuple[str, list[dict]]:
    """Body Markdown of one LM (R file) + its sections [{title, los}]."""
    body = next(root.iter(XH + "body"))
    parts, sections = [], []

    def walk(el):
        for c in el:
            if not isinstance(c.tag, str):
                continue
            tag = local(c)
            if _is_question_box(c):
                continue
            if _is_case_study(c):
                parts.append(conv.block(_case_study(c)))
                continue
            if tag == "section" and c.find(XH + "h2") is not None and "los" in cls(c.find(XH + "h2")):
                if sections:
                    sections[-1]["los"] += _los_of(c)
                continue
            if tag == "h1":
                t = text_of(c)
                sections.append({"title": t, "los": []})
                parts.append("\n## " + conv.inline(c).strip() + "\n\n")
                continue
            if tag in ("h2", "h3", "h4"):
                hashes = {"h2": "###", "h3": "####", "h4": "#####"}[tag]
                parts.append(f"\n{hashes} " + conv.inline(c).strip() + "\n\n")
                continue
            if tag in ("article", "section") and not any(_is_question_box(a) for a in [c]):
                walk(c)
                continue
            if tag == "p" and "eq-label" in cls(c):
                parts.append("*" + text_of(c).strip() + "*\n\n")
                continue
            parts.append(conv.block(c))

    walk(body)
    return tidy("".join(parts)), sections


def module_formulas(root, lm_meta: dict) -> list[dict]:
    out = []
    heading = ""
    order = 0
    prev_text = ""
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        tag = local(el)
        if tag in ("h1", "h2", "h3") and "los" not in cls(el):
            heading = text_of(el)
            continue
        if tag == "p" and "block-equation" not in cls(el) and "eq-label" not in cls(el):
            if not any(local(a) == "p" for a in el.iterancestors()):
                t = text_of(el)
                if t:
                    prev_text = t
            continue
        if tag == "p" and "block-equation" in cls(el):
            maths = [m for m in el if m.tag == MML + "math"] or list(el.iter(MML + "math"))
            if not maths:
                continue
            ancestors = list(el.iterancestors())
            if any(_is_question_box(a) for a in ancestors):
                continue
            if _in_case_mcq(el):
                continue   # inside a case-study question (in the bank already)
            in_example = any(local(a) == "figure" and ("example" in cls(a) or "shaded" in cls(a)
                                                       or "case-study" in cls(a)) for a in ancestors)
            label = ""
            div = el.getparent()
            sib = div.getprevious() if div is not None and local(div) == "div" else el.getprevious()
            if sib is not None and local(sib) == "p" and "eq-label" in cls(sib):
                label = text_of(sib).strip()
            order += 1
            out.append({**lm_meta, "order": order, "label": label, "section": heading,
                        "latex": " ".join(mathml_to_latex(m) for m in maths),
                        "intro": prev_text[-400:], "in_example": in_example, "anchor": el.get("id") or ""})
    return out


def glossary_of(zf, base: str, vol: int) -> list[dict]:
    name = f"{base}/glossary.xhtml"
    if name not in zf.namelist():
        return []
    root = parse_xhtml(zf, name)
    conv = Converter(vol, zf, base)
    out = []
    for dl in root.iter(XH + "dl"):
        dt = None
        for c in dl:
            if local(c) == "dt":
                dt = c
            elif local(c) == "dd" and dt is not None:
                out.append({"volume": vol, "id": dt.get("id"), "term": text_of(dt),
                            "definition": tidy(conv.children_md(c)).strip(), "lms": []})
                dt = None
    return out


def extract(vol: int):
    path = [os.path.join(EPUB_DIR, f) for f in os.listdir(EPUB_DIR) if f.endswith(f"L1V{vol}.ePub")][0]
    zf = zipfile.ZipFile(path)
    opf_name = [n for n in zf.namelist() if n.endswith(".opf")][0]
    base = os.path.dirname(opf_name)
    opf = zf.read(opf_name).decode("utf-8")
    man = {m.group(1): m.group(2) for m in re.finditer(r'<item[^>]*id="([^"]+)"[^>]*href="([^"]+)"', opf)}
    spine = [man[i] for i in re.findall(r'<itemref[^>]*idref="([^"]+)"', opf)]
    gloss = glossary_of(zf, base, vol)
    gidx = {g["id"]: g for g in gloss}
    modules, formulas = [], []
    lm_no = 0
    for href in spine:
        m = re.search(r"-L_(CFA\w+?)-L-s01\.xhtml$", href)
        if not m or m.group(1).startswith("CFAAPP"):
            continue
        code = m.group(1)
        lm_no += 1
        lroot = parse_xhtml(zf, f"{base}/{href}")
        title = text_of(next(lroot.iter(XH + "h1")))
        los = _los_of(lroot)
        rname = next(f"{base}/{h}" for h in spine if h.endswith(f"-R_{code}.xhtml"))
        rroot = parse_xhtml(zf, rname)
        conv = Converter(vol, zf, os.path.dirname(rname))
        md, sections = module_markdown(conv, rroot)
        meta = {"volume": vol, "topic": VOLUME_TOPIC[vol], "lm": lm_no, "code": code}
        modules.append({**meta, "title": title, "los": los, "sections": sections,
                        "md_file": f"V{vol:02d}_LM{lm_no:02d}.md", "chars": len(md)})
        os.makedirs(os.path.join(STUDY_DIR, "lm_md"), exist_ok=True)
        with open(os.path.join(STUDY_DIR, "lm_md", f"V{vol:02d}_LM{lm_no:02d}.md"), "w", encoding="utf-8") as f:
            f.write(f"# {title}\n\n" + md)
        formulas += module_formulas(rroot, meta)
        raw = zf.read(rname).decode("utf-8")
        for gid in dict.fromkeys(re.findall(r'glossary\.xhtml#([^"]+)"', raw)):
            if gid in gidx and lm_no not in gidx[gid]["lms"]:
                gidx[gid]["lms"].append(lm_no)
    return modules, gloss, formulas


def main(vols):
    sys.stdout.reconfigure(encoding="utf-8")
    os.makedirs(STUDY_DIR, exist_ok=True)
    acc = {"modules.json": [], "glossary.json": [], "formulas.json": []}
    for name in acc:
        p = os.path.join(STUDY_DIR, name)
        if os.path.exists(p):
            acc[name] = [x for x in json.load(open(p, encoding="utf-8")) if x["volume"] not in vols]
    for v in vols:
        mods, gloss, forms = extract(v)
        acc["modules.json"] += mods
        acc["glossary.json"] += gloss
        acc["formulas.json"] += forms
        print(f"V{v} {VOLUME_TOPIC[v]}: {len(mods)} LMs, {sum(m['chars'] for m in mods):,} chars, "
              f"glossary {len(gloss)} ({sum(1 for g in gloss if not g['lms'])} unlinked), formulas {len(forms)} "
              f"(labelled {sum(1 for f in forms if f['label'])}, in examples {sum(1 for f in forms if f['in_example'])})")
    for name, rows in acc.items():
        rows.sort(key=lambda x: (x["volume"], x.get("lm", 0), x.get("order", 0), x.get("term", "")))
        json.dump(rows, open(os.path.join(STUDY_DIR, name), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or list(range(1, 11)))
