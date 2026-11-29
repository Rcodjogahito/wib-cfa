"""Rich rendering of CFA 2027 content (src/styles.py)."""

import os

os.environ["WIB_FORCE_SQLITE"] = "1"
os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")

from src.styles import (  # noqa: E402
    fix_ligature_artifacts, is_rich, option_label, question_first_line, rich_md, split_vignette,
)


def test_classic_text_is_never_rich():
    for t in ["What is $11,943 worth?", "Use the (A) option [see table] | x |",
              "Price \\(not math\\)", "", "Plain explanation\nwith lines"]:
        assert not is_rich(t)
        assert option_label(t) == fix_ligature_artifacts(t)


def test_inline_and_display_math():
    md = rich_md("Return is \u27e6r=\\frac{P_1}{P_0}-1\u27e7 and\n\n\u27eaE=mc^2\u27eb\n\nend")
    assert "$r=\\frac{P_1}{P_0}-1$" in md
    assert "\n$$\nE=mc^2\n$$\n" in md


def test_currency_dollar_escaped_only_outside_math():
    md = rich_md("Costs $5 and \u27e6x=\\$\u27e7")
    assert md.startswith("Costs \\$5 and ")
    assert "$x=\\$$" in md   # formula content untouched


def test_adjacent_inline_formulas_never_form_display_delimiter():
    md = rich_md("E(P⟦_{t}⟧⟦_{+5}⟧) and costs \\⟦x⟧")
    assert "$$" not in md.replace("\\$$", "")
    assert "$_{t}$​$_{+5}$" in md
    # display formulas keep their own $$ lines
    assert "\n$$\nx\n$$\n" in rich_md("⟪x⟫")


def test_inline_mode_for_buttons():
    assert option_label("\u27eaa+b\u27eb") == "$a+b$"
    assert option_label("\u27e6\\sqrt{a\\times b}\u27e7") == "$\\sqrt{a\\times b}$"


def test_images_and_vignette():
    md = rich_md("See {{IMG:V1/fig.png|A chart [x]}} below")
    import re
    assert re.search(r"!\[A chart \(x\)\]\(https://[a-z0-9.]+supabase\.co/storage/v1/object/public/"
                     r"curriculum2027/V1/fig\.png\)", md), md
    v, stem = split_vignette("\u27ecV\u27ed\nCase text\n\u27ec/V\u27ed\n\nThe question?")
    assert v == "Case text" and stem == "The question?"
    assert question_first_line("\u27ecV\u27ed\nCase\n\u27ec/V\u27ed\n\nWhat is \u27e6x\u27e7 here?") == "What is … here?"
