"""
Mechanical checks of the phase-4 study notes and formula sheets written for one or more LMs.

  python scripts/curriculum2027/study_check.py V01_LM03 [V01_LM04 ...]
  python scripts/curriculum2027/study_check.py --all

For each LM:
  notes/<LM>.md        Markdown study note
  formulas/<LM>.json   [{"name", "formula", "where", "section"}]

Checks (any failure prints ERROR and the exit code is 1):
  - files exist, JSON parses, required keys, no empty values
  - every formula string and every "where" string of the formula sheet occurs word for word in the
    module source (comparison ignores whitespace only)
  - every display formula ⟪...⟫ of the note, and every inline formula ⟦...⟧ containing "=", occurs
    word for word in the module source (same comparison)
  - math delimiters balanced; no em dash outside formulas; no unfinished placeholder
  - each "## " heading of the note is the title of a section of the module (numbering included)
  - note length between 3% and 25% of the module text
  - a ratio given only as a table row: entry with "source_row" (whole table line of the module);
    the formula must be that row rebuilt mechanically (see table_row_formula)
"""

from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from study_extract import STUDY_DIR  # noqa: E402

MATH = re.compile(r"⟦(.*?)⟧|⟪(.*?)⟫", re.S)


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def words_lost(body: str) -> bool:
    """Two plain words outside \\text{} in a math block: KaTeX drops the space between them."""
    b = re.sub(r"\\(?:text|mathrm|operatorname|textbf|mathit)\{[^{}]*\}", "#", body)
    # a command (\times) or an explicit space (\ ) separates words visibly: not a lost space
    b = re.sub(r"\\[A-Za-z]+|\\ ", "#", b)
    return bool(re.search(r"[A-Za-z]{2,}\s+[A-Za-z]{2,}", b))


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _wrap(e: str) -> str:
    return f"({e})" if re.search(r"\s[+\-−–]\s", e) else e


def table_row_formula(src_lines: list[str], row: str):
    """A ratio the module gives only as a table row becomes "Name = Numerator / Denominator".

    `row` must be a whole table line of the module. Accepted shapes (a footnote letter " a".." e" is
    dropped at the end of a cell or before an operator):
      | Name | = | expression |                      -> Name = expression
      | Name | expression |   (2-column table)       -> Name = expression
      | Name | numerator | denominator |  in a table whose header is "| ... | Numerator | Denominator |"
                                                     -> Name = numerator / denominator
    Returns (formula, None) or (None, error)."""
    idx = [i for i, l in enumerate(src_lines) if l.strip() == row.strip()]
    if not idx:
        return None, "source_row is not a whole table line of the module"
    i = idx[0]
    cells = [re.sub(r"\s[a-e](?=$|\s[+\-−–/×])", "", c) for c in _cells(row)]
    cells = [c for c in cells if c] if len(cells) == 3 and cells[2] == "" else cells
    j = i
    while j > 0 and src_lines[j - 1].lstrip().startswith("|"):
        j -= 1
    header = _cells(src_lines[j])
    if len(cells) == 3 and cells[1] == "=":
        return f"{cells[0]} = {cells[2]}", None
    if len(cells) == 2 and cells[1]:
        return f"{cells[0]} = {cells[1]}", None
    if len(cells) == 3 and header[1:3] == ["Numerator", "Denominator"] and cells[1] and cells[2]:
        return f"{cells[0]} = {_wrap(cells[1])} / {_wrap(cells[2])}", None
    return None, "source_row shape not accepted (needs Name | = | expr, Name | expr, or a Numerator/Denominator table)"


def check(lm: str) -> list[str]:
    errs = []
    src_path = os.path.join(STUDY_DIR, "lm_md", lm + ".md")
    if not os.path.exists(src_path):
        return [f"{lm}: unknown module"]
    src = open(src_path, encoding="utf-8").read()
    # formulas corrected by the official errata (checked by the main session against the errata
    # page) are accepted in their corrected form: study/formula_fixes.json {lm: [{"fixed", "errata"}]}
    fixes_path = os.path.join(STUDY_DIR, "formula_fixes.json")
    fixes = json.load(open(fixes_path, encoding="utf-8")).get(lm, []) if os.path.exists(fixes_path) else []
    ssrc = squash(src) + "\u0000" + "\u0000".join(squash(w) for f in fixes
                                                     for w in (f["fixed"], "⟦" + f["fixed"] + "⟧", "⟪" + f["fixed"] + "⟫"))
    mods = {m["md_file"][:-3]: m for m in json.load(open(os.path.join(STUDY_DIR, "modules.json"), encoding="utf-8"))}
    mod = mods[lm]
    titles = {s["title"] for s in mod["sections"]}
    src_lines = src.splitlines()

    npath = os.path.join(STUDY_DIR, "notes", lm + ".md")
    fpath = os.path.join(STUDY_DIR, "formulas", lm + ".json")
    if not os.path.exists(npath):
        errs.append(f"{lm}: notes file missing")
        note = ""
    else:
        note = open(npath, encoding="utf-8").read()
    if not os.path.exists(fpath):
        errs.append(f"{lm}: formulas file missing")
        forms = []
    else:
        try:
            forms = json.load(open(fpath, encoding="utf-8"))
            assert isinstance(forms, list)
        except Exception as e:  # noqa: BLE001
            errs.append(f"{lm}: formulas JSON invalid: {e}")
            forms = []

    # formula sheet
    seen = set()
    for i, f in enumerate(forms):
        tag = f"{lm} formula {i + 1}"
        for k in ("name", "formula", "where", "section"):
            if k not in f:
                errs.append(f"{tag}: key '{k}' missing")
        if not (f.get("name") or "").strip() or not (f.get("formula") or "").strip():
            errs.append(f"{tag}: empty name or formula")
            continue
        for mm in MATH.finditer(f["formula"]):
            if words_lost(mm.group(1) if mm.group(1) is not None else mm.group(2)):
                errs.append(f"{tag} ({f['name']}): plain words inside math would lose their spaces")
        if f.get("source_row"):
            derived, err = table_row_formula(src_lines, f["source_row"])
            if err:
                errs.append(f"{tag} ({f['name']}): {err}")
            elif f["formula"] != derived:
                errs.append(f"{tag} ({f['name']}): formula must be exactly the row rebuilt: {derived}")
        elif squash(f["formula"]) not in ssrc:
            errs.append(f"{tag} ({f['name']}): formula not found word for word in the source: {f['formula'][:120]}")
        if "|" in f["formula"] and "\\" not in f["formula"]:
            errs.append(f"{tag} ({f['name']}): raw table cells in a formula (use source_row)")
        for w in f.get("where") or []:
            if squash(w) not in ssrc:
                errs.append(f"{tag} ({f['name']}): 'where' line not found in the source: {w[:120]}")
        if f.get("section") and f["section"] not in titles:
            errs.append(f"{tag}: section '{f['section']}' is not a section title of the module")
        # a sheet entry is either a relation (=, ≤, ~ ...) or an expression whose left side is the
        # entry name (Sharpe ratio = expression): an entry with neither a relation nor an operation
        # is a fragment ("Skew(X)" alone)
        has_rel = re.search(r"=|≤|≥|<|>|≪|≫|≈|\\sim|\\le\b|\\ge\b|\\leq|\\geq|\\approx|\\ll|\\gg|\\lt|\\gt",
                            f["formula"])
        has_op = re.search(r"[+\-−–×÷*/±^]|\\frac|\\pm|\\sqrt|\\times|\\cdot|divided|minus|multipl|"
                           r"\b(?:sum|product|ratio|less)\b|\b(?:Minus|Plus|Less):", f["formula"])
        if not has_rel and not has_op:
            errs.append(f"{tag} ({f['name']}): neither a relation nor an operation: a fragment, not a formula")
        key = squash(f["formula"])
        if key in seen:
            errs.append(f"{tag}: duplicate formula")
        seen.add(key)
        if "—" in f["name"]:
            errs.append(f"{tag}: em dash in name")

    sheet_text = "".join((f.get("formula") or "") + "".join(f.get("where") or []) for f in forms)
    for label, text in (("note", note), ("formula sheet", sheet_text)):
        if re.search(r"[\x00-\x09\x0b\x0c\x0e-\x1f]", text):
            errs.append(f"{lm}: control character in the {label} (a backslash such as \text was eaten when written)")

    if note:
        if note.count("⟦") != note.count("⟧") or note.count("⟪") != note.count("⟫"):
            errs.append(f"{lm}: unbalanced math delimiters in the note")
        for m in MATH.finditer(note):
            inline, display = m.group(1), m.group(2)
            body = display if display is not None else inline
            if words_lost(body):
                errs.append(f"{lm}: plain words inside math would lose their spaces (keep text formulas out "
                            f"of ⟦⟧/⟪⟫): {body[:100]}")
            if display is not None or "=" in body:
                if squash(body) not in ssrc:
                    errs.append(f"{lm}: note formula not found word for word in the source: {body[:120]}")
        # an official section title may contain an em dash: the heading keeps it
        prose = "\n".join(l for l in MATH.sub("", note).splitlines()
                           if not (l.startswith("## ") and l[3:].strip() in titles))
        if "—" in prose:
            n = prose.count("—")
            errs.append(f"{lm}: {n} em dash(es) in the note prose")
        if re.search(r"\bTODO\b|\bTBD\b|\[\.\.\.\]|XXX", prose):
            errs.append(f"{lm}: placeholder left in the note")
        for h in re.findall(r"^## (.+)$", note, re.M):
            if h.strip() not in titles:
                errs.append(f"{lm}: heading '## {h.strip()}' is not a section title of the module")
        ratio = len(note) / max(1, len(src))
        # Ethics: the exam tests the examples' reasoning, so the notes keep every example and its reason
        cap = 0.35 if lm.startswith("V10_") else 0.25
        if not 0.03 <= ratio <= cap:
            errs.append(f"{lm}: note length {len(note):,} chars = {ratio:.1%} of the module (expected 3-{cap:.0%})")
    return errs


def main(args):
    sys.stdout.reconfigure(encoding="utf-8")
    if args == ["--all"]:
        args = sorted(f[:-3] for f in os.listdir(os.path.join(STUDY_DIR, "notes")) if f.endswith(".md"))
    bad = 0
    for lm in args:
        errs = check(lm)
        if errs:
            bad += 1
            for e in errs:
                print("ERROR", e)
        else:
            print("OK", lm)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
