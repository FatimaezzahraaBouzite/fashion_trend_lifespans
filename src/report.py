"""Write outputs/results.md."""
import pandas as pd

from config import EARLY, LATE, MIN_FOLLOWUP_MAIN, OUT
from dataset import nice


def fmt_stats(name, r):
    km = r["km_median"]
    nb = r["n_by_cohort"]
    k12 = r["keep12_by_cohort"]
    return [f"**{name}** (n = {r['n']}: {nb.get(EARLY, 0)} {EARLY.lower()}, {nb.get(LATE, 0)} {LATE.lower()}; "
            f"{r['events']} dropped below half)", "",
            f"- Kaplan-Meier median months to below half: {EARLY.lower()} = {km.get(EARLY)}, {LATE.lower()} = {km.get(LATE)}.",
            f"- Log-rank test: chi2 = {r['logrank'][0]:.2f}, p = {r['logrank'][1]:.2f}.",
            f"- Cox model: hazard ratio per later peak year = {r['cox'][0]:.2f} "
            f"(95% CI {r['cox'][2][0]:.2f} to {r['cox'][2][1]:.2f}), p = {r['cox'][1]:.2f}. HR > 1 means later trends fade faster.",
            f"- Trends that dropped below half (n = {r['ols'][2]}): log(months) changes by {r['ols'][0]:+.2f} per peak year (p = {r['ols'][1]:.2f}).",
            f"- Share of peak left 12 months after the peak (n = {r['keep12_n']}): median {k12.get(EARLY, float('nan')):.0%} "
            f"({EARLY.lower()}) vs {k12.get(LATE, float('nan')):.0%} ({LATE.lower()}); "
            f"Spearman rho with peak year = {r['keep12'][0]:.2f}, p = {r['keep12'][1]:.2f}.",
            f"- Share of peak left 24 months after the peak (n = {r['keep24_n']}): median {r['keep24_by_cohort'].get(EARLY, float('nan')):.0%} "
            f"({EARLY.lower()}) vs {r['keep24_by_cohort'].get(LATE, float('nan')):.0%} ({LATE.lower()}).",
            f"- 'Dead' (below 20% of peak for 6+ months): {', '.join(nice(a) for a in r['deaths']) or 'none'}.", ""]


def write_results(t, main_set, wide, res, rob):
    tr = t[t.group == "trend"]
    L = ["# Results", "",
         f"Trends in the frame: {len(tr)}; with pageview data: {int(tr.n_months.notna().sum())}.",
         f"Main set (pre-registered rules, plus at least {MIN_FOLLOWUP_MAIN} months after the peak): {len(main_set)} trends.",
         f"Wide set (sensitivity, chosen after the main rules): {len(wide)} trends.", "",
         "## Measures", "",
         "| Trend | Set | Peak | Peak views/month | Rise (mo) | Months to below half | Width at half (mo) | Share of peak 12 mo later | 24 mo later |",
         "|---|---|---|---|---|---|---|---|---|"]
    both = t[t.main_set | t.wide_set].sort_values("peak_year")
    for _, r in both.iterrows():
        hl = f"{int(r.half_life)}" + ("" if r.half_event else "+ (still above)")
        rise = "" if pd.isna(r.rise) else f"{int(r.rise)}"
        k12 = "" if pd.isna(r.keep_12) else f"{r.keep_12:.0%}"
        st = "main" if r.main_set else "wide only"
        k24 = "" if pd.isna(r.keep_24) else f"{r.keep_24:.0%}"
        L.append(f"| {nice(r.article)} | {st} | {r.peak_month} | {int(r.raw_peak):,} | {rise} | {hl} | {int(r.width)} | {k12} | {k24} |")
    L += ["", "## Tests", ""] + fmt_stats("Main set", res["main"]) + fmt_stats("Wide set", res["wide"]) \
        + fmt_stats("Main set, platform-adjusted (divided by evergreen baseline)", res["adj"])
    L += ["## Platform check", "",
          f"Evergreen baseline (gothic, punk, preppy) in 2026 = {res['baseline_2026']:.2f}x its 2016-2019 average.", "",
          "## Robustness: threshold for 'below half'", "", rob.round(2).to_markdown(index=False), "",
          "## Robustness: where the cohort line is drawn", "", res["split"].to_markdown(index=False), "",
          "## Exclusions from the main set", "", "| Trend | Reason |", "|---|---|"]
    for _, r in tr[~tr.main_set].iterrows():
        why = r.excluded_because or ("peak is the latest month, no follow-up yet" if r.full_set else "")
        extra = " (in wide set)" if r.wide_set else ""
        L.append(f"| {nice(r.article)} | {why}{extra} |")
    text = "\n".join(L) + "\n"
    (OUT / "results.md").write_text(text, encoding="utf-8")
    return text
