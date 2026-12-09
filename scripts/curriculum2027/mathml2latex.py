"""
MathML -> LaTeX (KaTeX subset) for the CFA 2027 curriculum ePubs.

Covers every MathML element found in the 12 ePubs (survey of 4,841 formulas,
session 69): math mrow mstyle mi mn mo mtext msub msup msubsup mfrac msqrt mroot
mover munder munderover mfenced mtable mtr mtd mspace menclose maligngroup
malignmark. Unknown elements raise, so nothing is silently dropped.
"""

from __future__ import annotations

from lxml import etree

MML = "{http://www.w3.org/1998/Math/MathML}"

# Characters that need a LaTeX command (math mode).
_CHAR = {
    "−": "-", "–": "-", "—": "-", "‐": "-",
    "×": r"\times ", "÷": r"\div ", "·": r"\cdot ", "⋅": r"\cdot ", "∙": r"\cdot ",
    "≤": r"\le ", "≥": r"\ge ", "≠": r"\neq ", "≈": r"\approx ", "≅": r"\cong ",
    "±": r"\pm ", "∓": r"\mp ", "∞": r"\infty ", "→": r"\rightarrow ", "←": r"\leftarrow ",
    "⇒": r"\Rightarrow ", "↔": r"\leftrightarrow ", "∑": r"\sum ", "∏": r"\prod ",
    "∫": r"\int ", "√": r"\surd ", "∂": r"\partial ", "∈": r"\in ", "∉": r"\notin ",
    "⊂": r"\subset ", "∪": r"\cup ", "∩": r"\cap ", "∀": r"\forall ", "∃": r"\exists ",
    "…": r"\ldots ", "⋯": r"\cdots ", "′": "'", "″": "''", "∗": "*", "∣": "|", "‖": r"\|",
    "%": r"\%", "&": r"\&", "#": r"\#", "$": r"\$", "{": r"\{", "}": r"\}", "_": r"\_",
    "~": r"\sim ", "∼": r"\sim ", "^": r"\hat{}", "\\": r"\backslash ",
    "α": r"\alpha ", "β": r"\beta ", "γ": r"\gamma ", "δ": r"\delta ", "ε": r"\varepsilon ",
    "ϵ": r"\epsilon ", "ζ": r"\zeta ", "η": r"\eta ", "θ": r"\theta ", "λ": r"\lambda ",
    "μ": r"\mu ", "ν": r"\nu ", "ξ": r"\xi ", "π": r"\pi ", "ρ": r"\rho ", "σ": r"\sigma ",
    "τ": r"\tau ", "φ": r"\varphi ", "ϕ": r"\phi ", "χ": r"\chi ", "ψ": r"\psi ", "ω": r"\omega ",
    "Γ": r"\Gamma ", "Δ": r"\Delta ", "Θ": r"\Theta ", "Λ": r"\Lambda ", "Σ": r"\Sigma ",
    "Π": r"\Pi ", "Φ": r"\Phi ", "Ψ": r"\Psi ", "Ω": r"\Omega ",
    "⁡": "", "⁢": "", "⁣": "", "​": "", "﻿": "",
    "\xa0": r"\ ", " ": r"\,", " ": r"\,", " ": r"\ ", " ": r"\quad ",
    " ": r"\;", " ": r"\,", " ": r"\,",
}
# Characters escaped inside \text{...}
_TEXT_CHAR = {
    "\\": r"\textbackslash{}", "%": r"\%", "&": r"\&", "#": r"\#", "$": r"\$",
    "_": r"\_", "{": r"\{", "}": r"\}", "^": r"\^{}", "~": r"\~{}",
    "⁡": "", "⁢": "", "⁣": "", "​": "", "﻿": "",
    "\xa0": " ", " ": " ", " ": " ", " ": " ",
}
# Symbols without KaTeX text-mode glyphs: rendered through math commands.
# (The euro sign is kept as is: KaTeX has no glyph metrics for it but the
# browser renders it with a fallback font; replacing it would alter content.)
_CHAR.update({"∆": r"\Delta ", "µ": r"\mu ", "½": r"\tfrac{1}{2}"})
_GREEK = {k: v for k, v in _CHAR.items() if "Ͱ" <= k <= "Ͽ" or k in "∆µ½"}
# Inside \text{...}: Greek letters close the text group, go through math, and
# reopen it: \text{a}\sigma\text{b}. (Never "$\sigma$": the app delimits
# formulas with $, so an inner $ would end the formula early.)
_TEXT_CHAR.update({k: "}" + v.strip() + r"\text{" for k, v in _GREEK.items()})
# Inside \mathrm{...} (math mode): Greek letters as commands.
_MATHRM_CHAR = {**{k: v for k, v in _TEXT_CHAR.items() if k not in _GREEK}, **_GREEK}
_ACCENT = {"¯": r"\overline", "‾": r"\overline", "―": r"\overline", "_": r"\overline",
           "^": r"\hat", "ˆ": r"\hat", "~": r"\tilde", "˜": r"\tilde", "˙": r"\dot",
           "→": r"\vec", "⃗": r"\vec"}
_BIG_OPS = {"∑", "∏", "∫", "lim", "max", "min"}
_FUNCS = {"ln", "log", "exp", "sin", "cos", "tan", "max", "min", "lim", "det"}


class MathMLError(ValueError):
    pass


def _chars(s: str, table: dict) -> str:
    return "".join(table.get(c, c) for c in s)


def _text(el) -> str:
    return "".join(el.itertext())


def _strip(s: str) -> str:
    """Strip spaces without leaving a dangling backslash: a trailing explicit
    space (backslash + space) would otherwise leave a lone backslash that
    escapes the next brace."""
    s = s.strip()
    while s.endswith("\\") and (len(s) - len(s.rstrip("\\"))) % 2 == 1:
        s = s[:-1].strip()
    return s


def _group(s: str) -> str:
    return "{" + _strip(s) + "}"


def _conv(el) -> str:
    tag = etree.QName(el).localname
    kids = [c for c in el if isinstance(c.tag, str)]

    if tag in ("math", "mrow", "mstyle", "mpadded", "semantics", "mphantom"):
        return "".join(_conv(c) for c in kids)
    if tag in ("annotation", "annotation-xml", "maligngroup", "malignmark", "none"):
        return ""
    if tag == "mi":
        t = _text(el).strip()
        if not t:
            return ""
        if len(t) == 1:
            out = _chars(t, _CHAR)
            # mathvariant="normal" upright single letters
            if el.get("mathvariant") == "normal" and t.isalpha() and t.isascii():
                return r"\mathrm{" + t + "}"
            return out
        if t in _FUNCS:
            return "\\" + t + " "
        return r"\mathrm{" + _chars(t, _MATHRM_CHAR) + "}"
    if tag == "mn":
        t = _text(el).strip()
        t = t.replace(",", "{,}")  # thousands separators without math spacing
        return _chars(t, {k: v for k, v in _CHAR.items() if k not in "{}"})
    if tag == "mo":
        t = _text(el)
        if t.strip() == "" and t:
            return r"\ "
        return _chars(t.strip(), _CHAR)
    if tag == "mtext":
        t = _text(el)
        if not t.strip():
            return r"\ " if t else ""
        return r"\text{" + _chars(t, _TEXT_CHAR) + "}"
    if tag == "mspace":
        # a forced line break; resolved into array rows by mathml_to_latex
        return _NEWLINE if el.get("linebreak") == "newline" else r"\ "
    if tag == "msub":
        _need(el, kids, 2)
        return _group(_conv(kids[0])) + "_" + _group(_conv(kids[1]))
    if tag == "msup":
        _need(el, kids, 2)
        return _group(_conv(kids[0])) + "^" + _group(_conv(kids[1]))
    if tag == "msubsup":
        _need(el, kids, 3)
        return _group(_conv(kids[0])) + "_" + _group(_conv(kids[1])) + "^" + _group(_conv(kids[2]))
    if tag == "mfrac":
        _need(el, kids, 2)
        if el.get("linethickness") in ("0", "0px", "0pt"):
            return r"\genfrac{}{}{0pt}{}" + _group(_conv(kids[0])) + _group(_conv(kids[1]))
        return r"\frac" + _group(_conv(kids[0])) + _group(_conv(kids[1]))
    if tag == "msqrt":
        return r"\sqrt" + _group("".join(_conv(c) for c in kids))
    if tag == "mroot":
        _need(el, kids, 2)
        return r"\sqrt[" + _conv(kids[1]).strip() + "]" + _group(_conv(kids[0]))
    if tag == "mover":
        _need(el, kids, 2)
        acc = _text(kids[1]).strip()
        if acc in _ACCENT and etree.QName(kids[1]).localname == "mo":
            return _ACCENT[acc] + _group(_conv(kids[0]))
        return r"\overset" + _group(_conv(kids[1])) + _group(_conv(kids[0]))
    if tag == "munder":
        _need(el, kids, 2)
        base = _text(kids[0]).strip()
        if base in _BIG_OPS:
            return _conv(kids[0]) + "_" + _group(_conv(kids[1]))
        acc = _text(kids[1]).strip()
        if acc in ("_", "̲", "‗") and etree.QName(kids[1]).localname == "mo":
            return r"\underline" + _group(_conv(kids[0]))
        return r"\underset" + _group(_conv(kids[1])) + _group(_conv(kids[0]))
    if tag == "munderover":
        _need(el, kids, 3)
        base = _text(kids[0]).strip()
        if base in _BIG_OPS:
            return _conv(kids[0]) + "_" + _group(_conv(kids[1])) + "^" + _group(_conv(kids[2]))
        return (r"\overset" + _group(_conv(kids[2])) +
                _group(r"\underset" + _group(_conv(kids[1])) + _group(_conv(kids[0]))))
    if tag == "mfenced":
        op = el.get("open", "(")
        cl = el.get("close", ")")
        seps = el.get("separators", ",")
        parts = [_conv(c) for c in kids]
        body = ""
        for i, p in enumerate(parts):
            if i:
                body += (seps[min(i - 1, len(seps) - 1)] if seps.strip() else "")
            body += p
        return r"\left" + _delim(op) + " " + body + r" \right" + _delim(cl)
    if tag == "menclose":
        return "".join(_conv(c) for c in kids)
    if tag == "mtable":
        rows = [c for c in kids if etree.QName(c).localname in ("mtr", "mlabeledtr")]
        ncol = max((len([d for d in r if isinstance(d.tag, str)]) for r in rows), default=1)
        body = r" \\ ".join(
            " & ".join(_conv(d) for d in r if isinstance(d.tag, str)) for r in rows
        )
        return r"\begin{array}{" + "l" * ncol + "}" + body + r"\end{array}"
    if tag in ("mtr", "mlabeledtr"):
        return " & ".join(_conv(c) for c in kids)
    if tag == "mtd":
        return "".join(_conv(c) for c in kids)
    raise MathMLError(f"unsupported MathML element <{tag}>")


def _delim(d: str) -> str:
    d = d.strip()
    if d == "":
        return "."
    return {"{": r"\{", "}": r"\}", "|": "|", "‖": r"\|", "⌊": r"\lfloor", "⌋": r"\rfloor",
            "⌈": r"\lceil", "⌉": r"\rceil", "〈": r"\langle", "〉": r"\rangle",
            "⟨": r"\langle", "⟩": r"\rangle"}.get(d, d)


def _need(el, kids, n):
    if len(kids) != n:
        raise MathMLError(f"<{etree.QName(el).localname}> expects {n} children, got {len(kids)}")


def mathml_to_latex(el) -> str:
    """Convert an lxml <math> element to a LaTeX string (no delimiters)."""
    import re
    out = _rows(_conv(el))
    out = re.sub(r"[ \t]+", " ", out)
    return _strip(out)


_NEWLINE = "\x00NL\x00"


def _rows(s: str) -> str:
    """Forced line breaks (<mspace linebreak="newline">) at the top level become
    the rows of a left-aligned array, so a multi-line derivation does not
    collapse onto one line. Breaks nested inside a group fall back to a space."""
    if _NEWLINE not in s:
        return s
    rows, cur, depth, i = [], [], 0, 0
    while i < len(s):
        if s.startswith(_NEWLINE, i):
            if depth == 0:
                rows.append("".join(cur))
                cur = []
            else:
                cur.append(r"\ ")
            i += len(_NEWLINE)
            continue
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            cur.append(s[i:i + 2])
            i += 2
            continue
        depth += ch == "{"
        depth -= ch == "}"
        cur.append(ch)
        i += 1
    rows.append("".join(cur))
    rows = [_strip(r) for r in rows if _strip(r)]
    if len(rows) < 2:
        return rows[0] if rows else ""
    return r"\begin{array}{l}" + r" \\ ".join(rows) + r"\end{array}"
