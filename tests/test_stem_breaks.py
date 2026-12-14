"""
Session 72: data lines of a classic stem keep their own line (hard breaks),
while tables and lists still parse as tables and lists.

Run:  python -m pytest tests -q
"""

from markdown_it import MarkdownIt

from src.styles import _hard_breaks

MD = MarkdownIt("commonmark").enable("table")


def html(text):
    return MD.render(_hard_breaks(text))


def test_data_lines_stay_separate():
    out = html("Net income: $100\nDepreciation: 25\nIncrease in inventory: 17")
    assert out.count("<br />") == 2


def test_statements_stay_separate():
    out = html("Statement 1: Employees must place employer interests first.\nStatement 2: Senior management should not drive unethical behavior.")
    assert "<br />" in out


def test_table_still_a_table():
    out = html("An analyst gathers the following information:\n\n| Item | Value |\n| --- | --- |\n| Spot | 1.4356 |\n| CAD rate | 2.0% |\n")
    assert "<table>" in out and out.count("<tr>") == 3 and "<br />" not in out


def test_list_still_a_list():
    out = html("- Security 1 has the highest Jensen's alpha;\n- Security 2 has the highest information ratio;")
    assert out.count("<li>") == 2


def test_paragraphs_untouched():
    assert _hard_breaks("a\n\nb") == "a\n\nb"
