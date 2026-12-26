"""Do fashion trends die faster now? Full analysis: tables, stats and charts.

Run from the repo root:  python src/run_analysis.py
Inputs : data/trend_frame.csv, data/wikipedia_pageviews_monthly.csv
Outputs: outputs/tables/*.csv, outputs/figures/*.png, outputs/results.md
"""
import sys

import charts
from config import EARLY, FIG, TAB
from dataset import add_cohort, baseline_index, exclusion_reason, load, table
from report import write_results
from survival import robustness_cohort_split, robustness_thresholds, survival_stats


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    TAB.mkdir(parents=True, exist_ok=True)

    # measure every trend and pick the sets
    frame, series = load()
    base = baseline_index(series)
    t = table(frame, series)
    t["excluded_because"] = t.apply(exclusion_reason, axis=1)
    t = add_cohort(t)
    t.to_csv(TAB / "trend_measures.csv", index=False)
    main_set = t[t.main_set].copy()
    wide = t[t.wide_set].copy()
    sets = {"main": main_set, "wide": wide}

    # compare the cohorts
    res = {name: survival_stats(d) for name, d in sets.items()}
    for c, k in res["main"]["km"].items():
        k.to_csv(TAB / f"km_main_{'early' if c == EARLY else 'late'}.csv", index=False)
,
    # platform-adjusted series: divide each trend by the evergreen baseline
    adj = {a: (s / base.reindex(s.index)).dropna() for a, s in series.items()}
    ta = add_cohort(table(frame, adj))
    ta.to_csv(TAB / "trend_measures_platform_adjusted.csv", index=False)
    res["adj"] = survival_stats(ta[ta.article.isin(main_set.article)].copy())
    res["baseline_2026"] = float(base["2026-01":"2026-11"].mean())

    # robustness checks
    rob = robustness_thresholds(frame, series, sets)
    rob.to_csv(TAB / "robustness_thresholds.csv", index=False)
    res["split"] = robustness_cohort_split(sets)
    res["split"].to_csv(TAB / "robustness_cohort_split.csv", index=False)

    # figures and report
    charts.chart_hook(series)
    charts.chart_anatomy(series)
    charts.chart_small_multiples(series, main_set)
    charts.chart_km(res["main"]["km"], main_set)
    charts.chart_scatter(main_set, wide)
    charts.chart_controls(series, base)
    text = write_results(t, main_set, wide, res, rob)
    sys.stdout.reconfigure(encoding="utf-8")  # trend names include non-ASCII letters
    print('text')


if __name__ == "__main__":
    main()
