"""Diagnostic (30 questions) and Study pages, throwaway non-admin account."""
import re
import sys
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, ".")
from sweep import check, log, main_text, nav, open_sidebar  # noqa: E402  (no side effects: guarded below)

BASE = "https://wib-cfa.streamlit.app/~/+/"
OUT = sys.argv[1]


def vis_btn(pg, pattern, timeout):
    b = pg.locator("[data-testid='stMain']").get_by_role("button", name=re.compile(pattern)).first
    b.wait_for(state="visible", timeout=timeout)
    return b


def diagnostic(pg, U):
    for i in range(30):
        vis_btn(pg, rf"^A\.\s", 90000).click()
        vis_btn(pg, r"^Confirm$", 30000).click()
        if i == 29:  # the last confirmation shows the results directly
            break
        if i == 0:
            vis_btn(pg, r"^(Next question →|See my results →)$", 30000)
            check(pg, f"{U}_diag_answered")
        vis_btn(pg, r"^(Next question →|See my results →)$", 30000).click()
        time.sleep(1)
    pg.get_by_text(re.compile("Results by topic")).first.wait_for(timeout=90000)
    time.sleep(3)
    txt = main_text(pg)
    log(f"{U} diagnostic finished", "Results by topic" in txt and "recommended focus" in txt.lower(), "")
    check(pg, f"{U}_diag_results")


def study(pg, U):
    nav(pg, "Study Notes")
    pg.locator("[data-testid='stMain']").get_by_text("Choose a topic").first.wait_for(state="visible", timeout=120000)
    time.sleep(4)
    check(pg, f"{U}_study_default")
    tsel = pg.locator("[data-testid='stSelectbox']").filter(has_text="Choose a topic").first
    tsel.click()
    pg.get_by_role("option", name=re.compile("^Fixed Income")).click()
    time.sleep(5)
    if U == "2027":
        lm = pg.locator("[data-testid='stSelectbox']").filter(has_text="Learning module").first
        lm.click()
        pg.get_by_role("option", name=re.compile(r"^LM10 ")).click()
        time.sleep(5)
        check(pg, f"{U}_study_FI_LM10")
        pg.get_by_role("tab", name=re.compile("^Formulas")).click()
        time.sleep(3)
        log("2027 FI LM10 formulas rendered", pg.locator(".katex").count() > 0, f"katex={pg.locator('.katex').count()}")
        check(pg, f"{U}_study_FI_LM10_formulas")
        lm.click()
        pg.get_by_role("option", name=re.compile("^Formula sheet")).click()
        time.sleep(6)
        check(pg, f"{U}_study_FI_sheet")
    else:
        check(pg, f"{U}_study_FI")


if __name__ != "__main__":
    pass
else:
  with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1200, "height": 1600})
    pg.goto(BASE, timeout=120000)
    ps = pg.locator("input[aria-label='Pseudo']:visible").first
    ps.wait_for(timeout=240000)
    ps.fill("Auditbot")
    pg.locator("input[aria-label='Last 2 letters of your surname']:visible").first.fill("zz")
    pg.get_by_role("button", name="Enter WIB →").locator("visible=true").first.click()
    for U, label in (("2027", "Open 2027"), ("classic", "Open Classic")):
        try:
            btn = pg.get_by_role("button", name=re.compile(label))
            btn.first.wait_for(timeout=240000)
            for _ in range(3):
                btn.first.click()
                try:
                    pg.get_by_text("Choose your universe").first.wait_for(state="hidden", timeout=60000)
                    break
                except Exception:
                    pass
            time.sleep(4)
            if U == "2027":
                try:
                    diagnostic(pg, U)
                except Exception as e:
                    log(f"{U} diagnostic", False, repr(e))
                    pg.screenshot(path=f"{OUT}/{U}_diag_fail.png")
            try:
                study(pg, U)
            except Exception as e:
                log(f"{U} study", False, repr(e))
                pg.screenshot(path=f"{OUT}/{U}_study_fail.png")
        except Exception as e:
            log(f"open {U}", False, repr(e))
        if U == "2027":
            open_sidebar(pg)
            pg.locator("[data-testid='stSidebar']").get_by_role("button", name=re.compile("Switch universe")).click()
            time.sleep(5)
    b.close()
