"""Full production sweep with a throwaway non-admin account (pseudo Auditbot + zz).

Both universes: universe selector, 30-question diagnostic, home dashboard,
Study (module, formulas, formula sheet), Quiz (10 answered to the end),
Flashcards (8 rated), Exam Simulator (partial mock submitted), Progress.
Every page is checked for Streamlit exceptions, KaTeX errors, raw $$ and raw **.

  cd scripts/prod_sweep && python -X utf8 sweep.py <output folder>     (~25 min)

The account writes real rows: delete it afterwards (user_attempts,
user_flashcard_state, user_progress, user_sessions, user_universes, users
where email = 'auditbotzz'). Do not push during a run: a redeploy cuts it.
"""
import json
import re
import sys
import time

from playwright.sync_api import sync_playwright

OUT = sys.argv[1]
BASE = "https://wib-cfa.streamlit.app/~/+/"
LOG = []


def log(step, ok, info=""):
    LOG.append({"step": step, "ok": ok, "info": info})
    print(("OK  " if ok else "FAIL"), step, info[:160].replace("\n", " "), flush=True)


def main_text(pg):
    return pg.locator("[data-testid='stMain']").inner_text()


def check(pg, name):
    exc = pg.locator("[data-testid='stException']").count()
    kerr = pg.locator(".katex-error").count()
    txt = main_text(pg)
    raw = len(re.findall(r"\$\$", txt)) + len(re.findall(r"\*\*\w", txt))
    bad = exc or kerr or "Traceback" in txt or raw
    pg.screenshot(path=f"{OUT}/{name}.png", full_page=True)
    log(f"check {name}", not bad, f"exceptions={exc} katex_err={kerr} raw$$/**={raw}")
    return not bad


def open_sidebar(pg):
    link = pg.locator("[data-testid='stSidebar'] :text-is('Quiz')").first
    if link.count() and link.is_visible() and (link.bounding_box() or {}).get("x", -1) >= 0:
        return
    for sel in ("[data-testid='stExpandSidebarButton']", "[data-testid='stSidebarCollapsedControl'] button",
                "[data-testid='collapsedControl'] button"):
        c = pg.locator(sel)
        if c.count():
            c.first.click()
            time.sleep(1.5)
            return


def nav(pg, label):
    open_sidebar(pg)
    pg.locator(f"[data-testid='stSidebar'] :text-is('{label}'):visible").first.click()
    time.sleep(4)


def wait_text(pg, pattern, timeout=120000):
    pg.get_by_text(re.compile(pattern)).first.wait_for(timeout=timeout)


def click_btn(pg, pattern, timeout=60000):
    b = pg.get_by_role("button", name=re.compile(pattern)).first
    b.wait_for(timeout=timeout)
    b.click()
    time.sleep(1.5)


def answer_flow(pg, n, next_pat, last_pat, prefix):
    """Answer n questions: option A, Confirm if present, then next/last."""
    for i in range(n):
        click_btn(pg, r"^(✓ |✗ )?A\.\s")
        conf = pg.locator("[data-testid='stMain']").get_by_role("button", name=re.compile("^Confirm$")).first
        conf.wait_for(state="visible", timeout=30000)
        conf.click()
        time.sleep(1.5)
        if i == 0:
            check(pg, f"{prefix}_feedback")
        pat = last_pat if i == n - 1 else next_pat
        click_btn(pg, pat)


def run_universe(pg, U):
    # Home: initial diagnostic
    try:
        wait_text(pg, "Initial Diagnostic|Welcome")
        check(pg, f"{U}_home")
        if pg.get_by_text("Initial Diagnostic").count():
            from sweep2 import diagnostic as _diag
            _diag(pg, U)
            st = pg.get_by_role("button", name="Start training →")
            if st.count():
                st.first.click()
                time.sleep(4)
            check(pg, f"{U}_home_after_diag")
    except Exception as e:
        log(f"{U} diagnostic", False, repr(e))

    # Study
    try:
        from sweep2 import study as _study
        _study(pg, U)
    except Exception as e:
        log(f"{U} study", False, repr(e))

    # Quiz: 10 questions answered to the end
    try:
        nav(pg, "Quiz")
        click_btn(pg, "^Start quiz$", 120000)  # wait for the page
    except Exception:
        pass
    try:
        pg.locator("[data-testid='stSelectbox']").filter(has_text="Number of questions").first.click()
        pg.get_by_role("option", name="10").click()
        time.sleep(1)
        for _ in range(3):
            pg.get_by_role("button", name="Start quiz").click()
            try:
                pg.get_by_role("button", name=re.compile(r"^A\.\s")).first.wait_for(timeout=40000)
                break
            except Exception:
                time.sleep(3)
        check(pg, f"{U}_quiz_q1")
        answer_flow(pg, 10, r"^Next question →", r"^View results →", f"{U}_quiz")
        time.sleep(4)
        txt = main_text(pg)
        log(f"{U} quiz results shown", bool(re.search(r"\d+\s*/\s*10|%", txt)), txt[txt.find("Result"):][:120] if "Result" in txt else txt[:120])
        check(pg, f"{U}_quiz_results")
    except Exception as e:
        log(f"{U} quiz", False, repr(e))
        pg.screenshot(path=f"{OUT}/{U}_quiz_fail.png")

    # Flashcards
    try:
        nav(pg, "Flashcards")
        click_btn(pg, "^Reveal$", 120000)
        check(pg, f"{U}_flash_revealed")
        katex_cards = 0
        for _ in range(8):
            katex_cards += pg.locator("[data-testid='stMain'] .katex").count() > 0
            click_btn(pg, "I knew it")
            click_btn(pg, "^Reveal$")
        log(f"{U} flashcards 8 rated", True, f"cards with formulas: {katex_cards}")
    except Exception as e:
        log(f"{U} flashcards", False, repr(e))
        pg.screenshot(path=f"{OUT}/{U}_flash_fail.png")

    # Exam simulator: partial mock, 3 answers, submit
    try:
        nav(pg, "Exam Simulator")
        start = pg.get_by_role("button", name=re.compile("Start Mock Partial"))
        start.first.wait_for(timeout=120000)
        for _ in range(3):
            start.first.click()
            try:
                pg.get_by_role("button", name=re.compile(r"^A\.\s")).first.wait_for(timeout=60000)
                break
            except Exception:
                time.sleep(3)
        check(pg, f"{U}_exam_q1")
        for _ in range(3):
            click_btn(pg, r"^(● )?A\.\s")
            nxt = pg.get_by_role("button", name=re.compile(r"^Next"))
            if nxt.count():
                nxt.first.click()
                time.sleep(1.5)
        pg.get_by_role("button", name="Submit Exam").last.click()
        time.sleep(6)
        conf = pg.get_by_role("button", name=re.compile("Confirm|Yes"))
        if conf.count() and conf.first.is_visible():
            conf.first.click()
            time.sleep(6)
        txt = main_text(pg)
        log(f"{U} exam results shown", "Score" in txt or "score" in txt or "Results" in txt, "")
        check(pg, f"{U}_exam_results")
    except Exception as e:
        log(f"{U} exam", False, repr(e))
        pg.screenshot(path=f"{OUT}/{U}_exam_fail.png")

    # Progress
    try:
        nav(pg, "Progress")
        wait_text(pg, "Topic breakdown", 120000)
        time.sleep(3)
        txt = main_text(pg)
        if U == "2027":
            log("2027 module mastery filled", "Answer questions in the Quiz" not in txt and "Mastery by learning module" in txt)
        check(pg, f"{U}_progress")
    except Exception as e:
        log(f"{U} progress", False, repr(e))


if __name__ == "__main__":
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
                check(pg, f"selector_before_{U}")
                for _ in range(3):
                    btn.first.click()
                    try:
                        pg.get_by_text("Choose your universe").first.wait_for(state="hidden", timeout=60000)
                        break
                    except Exception:
                        pass
                time.sleep(4)
                run_universe(pg, U)
            except Exception as e:
                log(f"open {U}", False, repr(e))
            if U == "2027":
                open_sidebar(pg)
                pg.locator("[data-testid='stSidebar']").get_by_role("button", name=re.compile("Switch universe")).click()
                time.sleep(5)
        b.close()

    json.dump(LOG, open(f"{OUT}/sweep_log.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("FAILS:", sum(not x["ok"] for x in LOG), "of", len(LOG))
