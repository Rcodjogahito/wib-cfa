"""Rich (2027) question rendering: bold lead line like the classic, multi-line formulas."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "scripts", "curriculum2027"))

from lxml import etree  # noqa: E402

from mathml2latex import mathml_to_latex  # noqa: E402
from src.styles import _rich_stem_lead  # noqa: E402


def test_first_line_bold_with_inline_math_and_italics():
    first, rest = _rich_stem_lead("Price at *t* = 0, rate ⟦r_{1}⟧ is *closest* to:")
    assert first == "**Price at *t* = 0, rate $r_{1}$ is *closest* to:**"
    assert rest == ""


def test_inner_bold_becomes_italic():
    first, _ = _rich_stem_lead("Which statement does **not** apply?")
    assert first == "**Which statement does *not* apply?**"


def test_table_and_rest_kept_apart():
    first, rest = _rich_stem_lead("Based on the table:\n\n| A | B |\n| --- | --- |\n| 1 | 2 |")
    assert first == "**Based on the table:**"
    assert rest.strip().startswith("| A | B |")


def test_text_before_figure_bold_figure_left_alone():
    first, rest = _rich_stem_lead("Which shape? {{IMG:V6/x.png|alt}}The entity is the:")
    assert first == "**Which shape?**"
    assert rest.startswith("{{IMG:V6/x.png|alt}}")


def test_unsafe_first_lines_stay_plain():
    for stem in ("{{IMG:V2/a.png|alt}}\nQuestion?", "⟪x = 1⟫ holds when:", "| A |\n| --- |", "- item"):
        first, rest = _rich_stem_lead(stem)
        assert first == "" and rest == stem


def test_mathml_forced_line_breaks_become_rows():
    m = etree.fromstring(
        '<math xmlns="http://www.w3.org/1998/Math/MathML"><mi>a</mi><mo>=</mo><mn>1</mn>'
        '<mspace linebreak="newline"/><mi>b</mi><mo>=</mo><mn>2</mn><mspace/><mn>3</mn></math>')
    assert mathml_to_latex(m) == r"\begin{array}{l}a=1 \\ b=2\ 3\end{array}"
