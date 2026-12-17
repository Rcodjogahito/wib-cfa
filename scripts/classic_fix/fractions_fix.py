"""Rewrite 8 classic explanations whose formulas were flattened into empty "( )" by the
PDF extraction (fractions, subscripts), plus their 2027 copies. Same mechanics and
safety as subscripts.py (dry run by default, backup_subscripts_fractions.json,
read-back, log subscripts_applied_fractions.json); each field is
replaced whole, so the run aborts if the live text changed since the review.

  python -X utf8 fractions_fix.py [--apply]
"""
import json
import sys

import subscripts
from build import sb_client
from topics import fetch

NEW = {
    "0f051cab": {"explanation_en": (
        "FCFF = CFO + Interest × (1 − tax rate) − capital expenditures\n\n"
        "Tax rate = income tax expense / income before tax = 1,540 / 4,400 = 35%\n\n"
        "FCFF = 3,500 + [195 × (1 − 0.35)] − 727 = 3,500 + 126.75 − 727 = 2,899.75 ≈ $2,900")},
    "1b53b891": {"explanation_en": (
        "The variance of a portfolio's returns (σₚ²) is a measure of risk.  In a two-asset portfolio, the portfolio variance is a function of the weight (ie, proportion of total capital) and the risk (σ) of each asset as well as the correlation coefficient (ρ) between the assets' returns:\n\n"
        "σₚ² = w₁²σ₁² + w₂²σ₂² + 2 w₁ w₂ ρ σ₁ σ₂   (1 = Stock A, 2 = Stock B)\n"
        "σₚ² = (0.80² × 0.09²) + (0.20² × 0.10²) + (2 × 0.80 × 0.20 × 0.6 × 0.09 × 0.10)\n"
        "σₚ² = 0.005184 + 0.000400 + 0.001728 = 0.007312 ≈ 0.0073\n\n"
        "Portfolio variance expresses the degree of dispersion of a portfolio's returns around its mean.  The greater the dispersion, the higher the portfolio risk.\n\n"
        "(Choice B)  0.0085 results from using the weighted average of the two variances (0.80 × 0.0081 + 0.20 × 0.0100).  This ignores the effect of the correlation between the two assets' returns.\n"
        "(Choice C)  0.0855 is the portfolio's expected standard deviation (ie, the square root of its expected variance, √0.007312).")},
    "314733cf": {"explanation_en": (
        "The continuously compounded return is the natural log of the price relative:\n\n"
        "r = ln(S₁ / S₀) = ln(42.00 / 44.23) = ln(0.9496) = −0.0517 = −5.17%")},
    "3799897f": {"explanation_en": (
        "Investor utility (Uᵢ) measures an investor's degree of satisfaction with an investment. It is most useful in ranking an investor's choices regarding risk and return. An investor's utility is a function of the investment's expected return and risk and of the investor's risk-aversion level (A): Uᵢ = E(rᵢ) − ½ A σᵢ². An investor uses utility to decide which investments are most preferred. All investors seek to maximize their utility.\n"
        "An investor's level of risk aversion can be determined from the investor's type of behavior. Risk-averse investors prefer either less risk for a given return, or more return for a given level of risk. Risk-averse investors have positive risk aversion. Risk-neutral investors are indifferent to risk and have a risk aversion of zero. Risk-seeking investors derive pleasure from taking risk and have negative risk aversion.\n"
        "With respect to risk, the utility among different investors is usually not the same. If the variance of a risk-free asset (σᵢ²) is zero, then the utility of all investors is the risk-free rate. Here, this means that the risk-free rate of 2% equals investor utility regardless of risk aversion.\n"
        "(Choice A) Investors have utility for risk-free assets; however, their investment behavior or level of risk aversion will not affect the amount of their utility for risk-free assets.\n"
        "(Choice B) For the three types of investors, investor utility usually differs except when risk is zero.")},
    "bf65199e": {"explanation_en": (
        "TIPS adjust the principal for inflation, and the coupon is paid on the adjusted principal.\n\n"
        "Inflation-adjusted principal after six months = $100,000 × (1 + 0.025 / 2) = $100,000 × 1.0125 = $101,250\n\n"
        "Coupon payment = $101,250 × (0.04 / 2) = $2,025")},
    "de8b5a70": {"explanation_en": (
        "The cash conversion cycle, also called the net operating cycle, is:\n\n"
        "Cash conversion cycle = average days of receivables + average days of inventory − average days of payables\n\n"
        "The cash conversion cycle measures the length of time required to convert a firm's cash investment in inventory back into cash resulting from the sale of the inventory. A short cash conversion cycle is good because it indicates a relatively low investment in working capital.")},
    "e2885497": {"explanation_en": (
        "R₁ = −10,000 / 100,000 = −10%; R₂ = +9,000 / 90,000 = +10%\n\n"
        "Geometric mean = √[(0.90)(1.10)] − 1 = √0.99 − 1 = −0.005 or −0.5%\n\n"
        "An alternative way to get the geometric mean is:\n\n"
        "(ending value / beginning value)^(1/n) − 1 = (99,000 / 100,000)^(1/2) − 1 = √0.99 − 1 = −0.005 or −0.5%")},
    "f9a2595c": {"explanation_en": (
        "The p-value is the smallest level of significance for which the null hypothesis can be rejected. The decision to reject the null hypothesis rests on the level of significance (ie, alpha α) that is chosen by the tester. The rule is to reject the null hypothesis if the p-value is less than the α.\n"
        "Tests with smaller p-values provide stronger evidence against the null than tests with larger p-values. A small p-value arises when the test statistic falls far into the tail of the distribution, which indicates strong evidence for rejecting the null hypothesis: the sample mean (x̄) is far from the hypothesized population mean (μ₀).\n"
        "(Choice B) The smaller the p-value, the stronger the evidence for rejecting, not for supporting, the null hypothesis.\n"
        "(Choice C) The smaller the p-value, the further the sample estimate is from the hypothesized population parameter.")},
}


if __name__ == "__main__":
    sb = sb_client()
    live = {r["id"][:8]: r for r in fetch(sb, "questions", "id,explanation_en", universe="classic")}
    # whole-field replacement expressed as one exact substitution (old text after the
    # no-break-space normalisation that subscripts.apply_fixes performs)
    subscripts.FIXES = {
        pre: {f: [(live[pre][f].replace("\xa0", " "), new)] for f, new in fields.items()}
        for pre, fields in NEW.items()
    }
    subscripts.main("--apply" in sys.argv, tag="fractions")
