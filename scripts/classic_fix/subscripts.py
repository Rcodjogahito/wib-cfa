"""Restore subscripts lost in PDF extraction (H0/Ha, s_e, PV-/PV+, D1/E1, b1) in 15
classic questions, plus the 2027 copies whose field still equals the classic text.

Each fix is an exact (old -> new) substring replacement on one field; a fix whose old
text is not found exactly once aborts the run before any write.

  python -X utf8 subscripts.py            dry run (prints the new fields)
  python -X utf8 subscripts.py --only=f076766b [--apply]   one item (added after the first run)
  python -X utf8 subscripts.py --apply    writes, re-reads each row, logs subscripts_applied.json
Backup of every touched row (classic and 2027): backup_subscripts.json
"""
import json
import sys

from build import sb_client
from topics import fetch

FIXES = {
    "f076766b": {"explanation_en": [
        ("reject a null hypothesis (H ) based on statistical tests.  In this question, the null hypothesis states that the firm's average annual returns are 20% ( ).  Conversely, the alternative hypothesis states that the firm's average annual returns are not 20% ( ). There are two types of errors associated with decision-making surrounding hypothesis testing. Type I error: Rejecting the null hypothesis when it is true Type II error: Failing",
         "reject a null hypothesis (H₀) based on statistical tests.  In this question, the null hypothesis states that the firm's average annual returns are 20% (H₀: μ = 20%).  Conversely, the alternative hypothesis states that the firm's average annual returns are not 20% (Hₐ: μ ≠ 20%). There are two types of errors associated with decision-making surrounding hypothesis testing:\n- Type I error: Rejecting the null hypothesis when it is true\n- Type II error: Failing"),
        ("when it is false Here, the null hypothesis", "when it is false\n\nHere, the null hypothesis"),
    ]},
    "20d44387": {"explanation_en": [
        ("a null hypothesis (H ). In this question, the null hypothesis should\n0\nstate that the monthly return standard deviation is greater than or equal to 6% (H : σ ≥ 6%). Conversely, the alternative hypothesis should state\n0\nthat the standard deviation is less than 6% (H : σ < 6%).\na\n",
         "a null hypothesis (H₀). In this question, the null hypothesis should state that the monthly return standard deviation is greater than or equal to 6% (H₀: σ ≥ 6%). Conversely, the alternative hypothesis should state that the standard deviation is less than 6% (Hₐ: σ < 6%).\n"),
        ("must reject the null hypothesis (H ) to accept the\n0\nalternative hypothesis (H ). The decision to reject or not reject the null hypothesis is based on statistical sampling results. For that reason, the\na\ndecision",
         "must reject the null hypothesis (H₀) to accept the alternative hypothesis (Hₐ). The decision to reject or not reject the null hypothesis is based on statistical sampling results. For that reason, the decision"),
        ("rejects the null hypothesis (H : σ ≥ 6%). This rejection decision is correct if the null hypothesis is false,\n0\nmeaning σ < 6%.",
         "rejects the null hypothesis (H₀: σ ≥ 6%). This rejection decision is correct if the null hypothesis is false, meaning σ < 6%."),
    ]},
    "3272b38b": {"question_en": [
        ("for each test: H : population mean is less than or equal to zero 0 H : population mean is greater than zero 1 The tests",
         "for each test:\n\nH₀: population mean is less than or equal to zero\nH₁: population mean is greater than zero\n\nThe tests"),
    ]},
    "4cb77cce": {"explanation_en": [
        ("Economies of scale applies to firms with production output below (to the left of) Q on the x-axis of the above chart. The downward (negative)\na\nslope of the long-run average cost curve below Q reflects the decrease in unit costs as the size (scale) of operations increases up to that level. In\na\nsuch circumstances,",
         "Economies of scale apply to firms whose output is below the level at which the long-run average cost curve reaches its minimum (Qₐ). The downward (negative) slope of the long-run average cost curve below Qₐ reflects the decrease in unit costs as the size (scale) of operations increases up to that level. In such circumstances,"),
    ]},
    "5453e1f9": {"explanation_en": [
        ("intrinsic value (P ), which in turn can be used to calculate a justified forward P/E ratio.\n0\nThe inclusion",
         "intrinsic value (P₀), which in turn can be used to calculate a justified forward P/E ratio: P₀ / E₁ = (D₁ / E₁) / (r − g).\nThe inclusion"),
        ("difference between rand g,", "difference between r and g,"),
        ("(D / E ). An increase to g will\n1 1\nresult in the same proportional increases to D and E since",
         "(D₁ / E₁). An increase to g will result in the same proportional increases to D₁ and E₁ since"),
        ("same estimated growth rate;\n1 1\ntherefore,", "same estimated growth rate; therefore,"),
    ]},
    "5bed5d48": {"explanation_en": [
        ("the current value of the bond (PV ) is not given, so one can use the price when the\n0\nyield decreases (PV ) and the price when the yield increases (PV ):\n− +\n",
         "the current value of the bond (PV₀) is not given, so one can use the price when the yield decreases (PV₋) and the price when the yield increases (PV₊):\n\nPVBP = (PV₋ − PV₊) / 2 = (101.3167 − 100.9711) / 2 = 0.3456 / 2 = 0.1728\n\n"),
        ("(Choice C) 0.3456 is the result of subtracting PV from PV .\n+ −",
         "(Choice C) 0.3456 is the result of subtracting PV₊ from PV₋ without dividing by 2."),
    ]},
    "6900a669": {
        "option_a": [("H : FCF ≠ 0; reject the null hypothesis. 0", "H₀: FCF ≠ 0; reject the null hypothesis.")],
        "option_b": [("H : FCF = 0; reject the null hypothesis. 0", "H₀: FCF = 0; reject the null hypothesis.")],
        "option_c": [("H : FCF = 0; cannot reject", "H₀: FCF = 0; cannot reject")],
    },
    "795b04af": {"explanation_en": [
        ("Here, H o : μ ≤ 18 inches and H : μ > 18 inches. Type II error is failing to reject a null hypothesis when it is a actually false.",
         "Here, H₀: μ ≤ 18 inches and Hₐ: μ > 18 inches. Type II error is failing to reject a null hypothesis when it is actually false."),
    ]},
    "963dc07f": {"explanation_en": [
        ("reject the null hypothesis (H ) and accept the alternative hypothesis (H ).  It is common to express the claim in the form of H .",
         "reject the null hypothesis (H₀) and accept the alternative hypothesis (Hₐ).  It is common to express the claim in the form of Hₐ."),
        ("the null hypothesis, or H : µ ≥ 32.", "the null hypothesis, or H₀: µ ≥ 32."),
        ("the alternative hypothesis, or H : µ < 32. A rejection of the null hypothesis (H : µ ≥ 32) means that there is sufficient evidence to support the alternative hypothesis (H : µ < 32)",
         "the alternative hypothesis, or Hₐ: µ < 32. A rejection of the null hypothesis (H₀: µ ≥ 32) means that there is sufficient evidence to support the alternative hypothesis (Hₐ: µ < 32)"),
    ]},
    "9a86d16b": {
        "option_b": [("standard error of the estimate (s ) is 2.386. e", "standard error of the estimate (sₑ) is 2.386.")],
        "explanation_en": [("The standard error of the estimate (s ) measures the accuracy of the regression.\ne\n",
                            "The standard error of the estimate (sₑ) measures the accuracy of the regression.\n")],
    },
    "9cf9f9a6": {
        "question_en": [("coefficient of determination (R ) and", "coefficient of determination (R²) and")],
        "explanation_en": [
            ("The standard error of the estimate (s ) is an absolute", "The standard error of the estimate (sₑ) is an absolute"),
            ("Since s  is the square root of the mean square error (MSE) ,", "Since sₑ is the square root of the mean square error (MSE),"),
            ("Smaller values of s  mean", "Smaller values of sₑ mean"),
            ("In this scenario, s  is the correct statistic", "In this scenario, sₑ is the correct statistic"),
            ("coefficient of determination (R ) and the F-statistic", "coefficient of determination (R²) and the F-statistic"),
            ("will need to know n to calculate s . (Choices B and C)  The regression coefficients (ie, the intercept and the slope, and the correlation between the variables are not necessary to calculate s .",
             "will need to know n to calculate sₑ = √[SSE / (n − 2)]. (Choices B and C)  The regression coefficients (ie, the intercept and the slope) and the correlation between the variables are not necessary to calculate sₑ."),
        ],
    },
    "d728c30c": {"explanation_en": [
        ("reject a null hypothesis (H ) based on statistical tests. In this question, the null\n0\nhypothesis states that the country's average inflation is 2% (H : μ = 2%). Conversely, the alternative hypothesis states that the country's average\n0\ninflation is not 2% (H : μ ≠ 2%).\na\n",
         "reject a null hypothesis (H₀) based on statistical tests. In this question, the null hypothesis states that the country's average inflation is 2% (H₀: μ = 2%). Conversely, the alternative hypothesis states that the country's average inflation is not 2% (Hₐ: μ ≠ 2%).\n"),
        ("null hypothesis (H : μ = 2%) when the actual average inflation is 2%.\n0\n(Choice C)",
         "null hypothesis (H₀: μ = 2%) when the actual average inflation is 2%.\n(Choice C)"),
        ("reject the null\nhypothesis (H : μ = 2%).\n0", "reject the null\nhypothesis (H₀: μ = 2%)."),
    ]},
    "ded06d8a": {"explanation_en": [
        ("The standard error of the estimate (s ) measures the accuracy of a regression as the average distance between each predicted and observed\ne\nindependent variable (Y).",
         "The standard error of the estimate (sₑ) measures the accuracy of a regression as the average distance between each predicted and observed value of the dependent variable (Y)."),
        ("Smaller values of s mean that the regression has smaller errors; therefore, the regression line is a\ne\nbetter fit",
         "Smaller values of sₑ mean that the regression has smaller errors; therefore, the regression line is a better fit"),
        ("the root mean square error (MSE)", "the root mean square error (√MSE)"),
    ]},
    "dfa7cd59": {"explanation_en": [
        ("(H : µ ≤\n0 0\n20%) and accept the alternative hypothesis that the average annual return is greater than 20% (H : µ > 20%).\na 0\n",
         "(H₀: µ ≤ 20%) and accept the alternative hypothesis that the average annual return is greater than 20% (Hₐ: µ > 20%).\n"),
        ("The rejection point values become larger as alpha (p) decreases, as illustrated above.",
         "The rejection point values become larger as alpha (α) decreases."),
        ("\nExplain hypothesis testing and its components, including statistical significance, Type I and Type II errors, and the power of a test.", ""),
    ]},
    "e24951ae": {"explanation_en": [
        ("not greater than 2% (H : μ ≤ 2%). The analyst would have made the\n0\nstatistically correct",
         "not greater than 2% (H₀: μ ≤ 2%). The analyst would have made the statistically correct"),
    ]},
    "fb68b8cb": {
        "question_en": [("null hypothesis (H ) that the slope", "null hypothesis (H₀) that the slope")],
        "option_a": [("reject H since", "reject H₀ since")],
        "option_b": [("reject H since", "reject H₀ since")],
        "option_c": [("fail to reject H since", "fail to reject H₀ since")],
        "explanation_en": [
            ("then reject (fail to reject) H .\n0\n", "then reject (fail to reject) H₀.\n"),
            ("the null hypothesis (H ) states that the slope (b ) equals zero (ie, Xis not useful to predict Y). The step-by-step\n0 1\nprocess",
             "the null hypothesis (H₀) states that the slope (b₁) equals zero (ie, X is not useful to predict Y). The step-by-step process"),
            ("since H cannot be rejected, there is not sufficient evidence to indicate that the slope is different from zero. Therefore, the debt-\n0\nto-equity ratio",
             "since H₀ cannot be rejected, there is not sufficient evidence to indicate that the slope is different from zero. Therefore, the debt-to-equity ratio"),
        ],
    },
}


def apply_fixes(text, fixes, label):
    text = text.replace("\xa0", " ")  # the source mixes no-break spaces into sentence gaps
    for old, new in fixes:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"{label}: expected 1 match, found {n}: {old[:70]!r}")
        text = text.replace(old, new)
    return text


def main(write, tag=None):
    sb = sb_client()
    classic = fetch(sb, "questions", "*", universe="classic")
    by_pre = {r["id"][:8]: r for r in classic}
    copies = [r for r in fetch(sb, "questions", "*", universe="2027") if r.get("item_type") == "classic"]

    plan = []  # (row, {field: new})
    only = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")]
    for pre, fields in FIXES.items():
        if only and pre not in only:
            continue
        row = by_pre[pre]
        new = {f: apply_fixes(row[f], fx, f"{pre}.{f}") for f, fx in fields.items()}
        plan.append((row, new))
        for c in copies:
            meta = c.get("meta") or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            if meta.get("classic_id") != row["id"]:
                continue
            upd = {f: v for f, v in new.items() if c.get(f) == row[f]}
            if upd:
                plan.append((c, upd))
    print(f"{len(plan)} rows to update ({sum(1 for r, _ in plan if r['universe'] == 'classic')} classic)")
    if not write:
        for r, upd in plan:
            if r["universe"] == "classic":
                for f, v in upd.items():
                    print(f"--- {r['id'][:8]} {f}\n{v}\n")
        return
    tag = tag or ("_".join(only) if only else "")
    bfile = f"backup_subscripts_{tag}.json" if tag else "backup_subscripts.json"
    json.dump([r for r, _ in plan], open(bfile, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log = []
    for r, upd in plan:
        sb.table("questions").update(upd).eq("id", r["id"]).execute()
        back = sb.table("questions").select(",".join(upd)).eq("id", r["id"]).execute().data[0]
        ok = all(back[f] == v for f, v in upd.items())
        log.append({"id": r["id"], "universe": r["universe"], "fields": list(upd), "ok": ok})
    lfile = f"subscripts_applied_{tag}.json" if tag else "subscripts_applied.json"
    json.dump(log, open(lfile, "w", encoding="utf-8"), indent=1)
    print("written", len(log), "failed", sum(not x["ok"] for x in log))


if __name__ == "__main__":
    main("--apply" in sys.argv)
