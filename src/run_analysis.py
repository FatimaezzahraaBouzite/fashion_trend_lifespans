"""Do fashion trends die faster now? Full analysis: tables, stats and charts.

Run from the repo root:  python src/run_analysis.py
Inputs : data/trend_frame.csv, data/wikipedia_pageviews_monthly.csv
Outputs: outputs/tables/*.csv, outputs/figures/*.png, outputs/results.md
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
from statsmodels.duration.hazard_regression import PHReg
from statsmodels.duration.survfunc import survdiff
import statsmodels.formula.api as smf

sys.path.insert(0, str(Path(__file__).parent))
from lifespan import measures, smooth_scale, kaplan_meier, km_median  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIG, TAB = ROOT / "outputs" / "figures", ROOT / "outputs" / "tables"
FIG.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

# Pre-registered inclusion rules (set before looking at the curves)
MIN_PEAK = 3000          # peak monthly views
MIN_MONTHS = 36          # months observed from the article's first month
MAX_FIRST_SHARE = 0.50   # exclude if the first month is already >= 50% of peak
# Extra rule for the decay-only set: the peak must be observed and followed up
MIN_AFTER_PEAK = 12      # wide (sensitivity) set: months of follow-up after the peak
MIN_PEAK_POS = 6         # wide set: the peak comes at least 6 months into the data
MIN_FOLLOWUP_MAIN = 3    # a trend needs a few months after its peak to measure decay
SPLIT_YEAR = 2023        # cohorts: peaked before 2023 vs 2023 or later
# Controls with a usable continuous history (Grunge_(fashion) is a 2026 split,
# Hip-hop_fashion was a redirect until Dec 2024; see README)
BASELINE_CONTROLS = ["Gothic_fashion", "Punk_fashion", "Preppy"]

# Palette (reference palette, light mode)
BLUE, ORANGE, GRAY, INK, INK2 = "#257de0", "#f47230", "#9a9a9a", "#191919", "#666666"
plt.rcParams.update({
    "font.size": 11, "axes.edgecolor": "#cccccc", "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": "#eeeeee",
    "grid.linewidth": 0.8, "axes.titlecolor": INK, "axes.titleweight": "bold",
    "axes.titlesize": 13, "axes.titlelocation": "left", "figure.dpi": 150,
    "savefig.bbox": "tight", "lines.linewidth": 2,
})
SOURCE = "Data: Wikipedia pageviews (Wikimedia REST API, CC0), English Wikipedia, human traffic, Jul 2015 - Nov 2026."


def nice(a):
    return a.replace("_", " ").replace(" (subculture)", "").replace(
        " (contemporary subculture)", "").replace(" aesthetic", "")


def load():
    frame = pd.read_csv(ROOT / "data" / "trend_frame.csv")
    pv = pd.read_csv(ROOT / "data" / "wikipedia_pageviews_monthly.csv")
    pv["t"] = pd.PeriodIndex(pv.timestamp, freq="M")
    series = {}
    for a, g in pv.groupby("article"):
        s = g.set_index("t").views.sort_index()
        # months missing inside an article's range are months with no views
        s = s.reindex(pd.period_range(s.index.min(), s.index.max(), freq="M"), fill_value=0)
        series[a] = s
    return frame, series


def baseline_index(series):
    """Platform baseline: mean of evergreen controls, each scaled to its 2016-2019 mean."""
    cols = []
    for a in BASELINE_CONTROLS:
        s = series[a]
        cols.append(s / s["2016-01":"2019-12"].mean())
    idx = pd.concat(cols, axis=1).mean(axis=1)
    return idx.rolling(3, center=True, min_periods=1).mean()


def table(frame, series, **kw):
    rows = []
    for _, f in frame.iterrows():
        a = f.article
        if a not in series:
            rows.append(dict(article=a, group=f.group, status="no data"))
            continue
        m = measures(series[a], **kw)
        m.update(article=a, group=f.group)
        rows.append(m)
    t = pd.DataFrame(rows)
    trend = t.group == "trend"
    has = t.n_months.notna()
    t["full_set"] = (trend & has & (t.raw_peak >= MIN_PEAK) & (t.n_months >= MIN_MONTHS)
                     & (t.first_share < MAX_FIRST_SHARE))
    t["main_set"] = t.full_set & (t.months_after_peak >= MIN_FOLLOWUP_MAIN)
    # wide set (sensitivity, chosen after the main rules): any trend with enough
    # volume whose peak comes at least 6 months into its data and that has
    # 12+ months of follow-up, whatever its share of peak in the first month
    pk_pos = t.n_months - 1 - t.months_after_peak
    t["wide_set"] = (trend & has & (t.raw_peak >= MIN_PEAK) & (pk_pos >= MIN_PEAK_POS)
                     & (t.months_after_peak >= MIN_AFTER_PEAK))
    return t


def exclusion_reason(r):
    if r.get("status") == "no data":
        return "no pageview data"
    if r.group != "trend":
        return "control"
    if r.raw_peak < MIN_PEAK:
        return f"peak below {MIN_PEAK:,} views"
    if r.n_months < MIN_MONTHS:
        return f"fewer than {MIN_MONTHS} months of data"
    if r.first_share >= MAX_FIRST_SHARE:
        return "already at >=50% of peak in first month"
    return ""


EARLY, LATE = f"Peaked before {SPLIT_YEAR}", f"Peaked {SPLIT_YEAR} or later"


def cohort(y):
    return EARLY if y < SPLIT_YEAR else LATE


def survival_stats(d):
    """Cohort KM medians, log-rank, Cox (per peak year) and the OLS check on one set."""
    out = {"n": len(d), "events": int(d.half_event.sum())}
    out["km"] = {c: kaplan_meier(g.half_life, g.half_event) for c, g in d.groupby("cohort")}
    out["km_median"] = {c: km_median(k) for c, k in out["km"].items()}
    out["n_by_cohort"] = d.cohort.value_counts().to_dict()
    grp = (d.cohort == LATE).astype(int).values
    out["logrank"] = survdiff(d.half_life.values, d.half_event.values, grp)
    ph = PHReg.from_formula("half_life ~ peak_year", d, status=d.half_event.values).fit()
    out["cox"] = (float(np.exp(ph.params[0])), float(ph.pvalues[0]),
                  np.exp(ph.conf_int()[0]).tolist())
    ev = d[d.half_event == 1]
    ols = smf.ols("np.log(half_life) ~ peak_year", ev).fit()
    out["ols"] = (float(ols.params["peak_year"]), float(ols.pvalues["peak_year"]), len(ev))
    k12 = d.dropna(subset=["keep_12"])
    out["keep12_n"] = len(k12)
    out["keep12"] = stats.spearmanr(k12.peak_year, k12.keep_12) if len(k12) > 2 else (np.nan, np.nan)
    out["keep12_by_cohort"] = k12.groupby("cohort").keep_12.median().to_dict()
    k24 = d.dropna(subset=["keep_24"])
    out["keep24_n"] = len(k24)
    out["keep24_by_cohort"] = k24.groupby("cohort").keep_24.median().to_dict()
    out["deaths"] = d[d.death_event == 1].article.tolist()
    return out


def main():
    frame, series = load()
    base = baseline_index(series)
    t = table(frame, series)
    t["excluded_because"] = t.apply(exclusion_reason, axis=1)
    t["cohort"] = t.peak_year.map(lambda y: cohort(y) if pd.notna(y) else None)
    t.to_csv(TAB / "trend_measures.csv", index=False)

    main_set = t[t.main_set].copy()
    wide = t[t.wide_set].copy()
    res = {"main": survival_stats(main_set), "wide": survival_stats(wide)}
    for c, k in res["main"]["km"].items():
        k.to_csv(TAB / f"km_main_{'early' if c == EARLY else 'late'}.csv", index=False)

    # platform-adjusted series: divide each trend by the evergreen baseline
    adj = {a: (s / base.reindex(s.index)).dropna() for a, s in series.items()}
    ta = table(frame, adj)
    ta["cohort"] = ta.peak_year.map(lambda y: cohort(y) if pd.notna(y) else None)
    res["adj"] = survival_stats(ta[ta.article.isin(main_set.article)].copy())
    ta.to_csv(TAB / "trend_measures_platform_adjusted.csv", index=False)
    res["baseline_2026"] = float(base["2026-01":"2026-11"].mean())

    # robustness: other thresholds for "below half"
    rob = []
    for thr in (0.4, 0.5, 0.6):
        tt = table(frame, series, half=thr)
        tt["cohort"] = tt.peak_year.map(lambda y: cohort(y) if pd.notna(y) else None)
        for name, arts in (("main", main_set.article), ("wide", wide.article)):
            d = tt[tt.article.isin(arts)]
            r = survival_stats(d)
            rob.append(dict(set=name, threshold=thr, n=r["n"], events=r["events"],
                            km_median_early=r["km_median"].get(EARLY),
                            km_median_late=r["km_median"].get(LATE),
                            cox_hr_per_year=r["cox"][0], cox_p=r["cox"][1]))
    rob = pd.DataFrame(rob)
    rob.to_csv(TAB / "robustness_thresholds.csv", index=False)

    # robustness: where the cohort line is drawn (the Cox model needs no line)
    spl = []
    for yr in (2021, 2022, 2023, 2024):
        for name, d in (("main", main_set), ("wide", wide)):
            e, l = d[d.peak_year < yr], d[d.peak_year >= yr]
            spl.append(dict(set=name, split=f"before {yr} vs {yr}+", n_early=len(e), n_late=len(l),
                            km_median_early=km_median(kaplan_meier(e.half_life, e.half_event)) if len(e) else np.nan,
                            km_median_late=km_median(kaplan_meier(l.half_life, l.half_event)) if len(l) else np.nan))
    spl = pd.DataFrame(spl)
    spl.to_csv(TAB / "robustness_cohort_split.csv", index=False)
    res["split"] = spl

    chart_hook(series)
    chart_anatomy(series)
    chart_small_multiples(series, main_set)
    chart_km(res["main"]["km"], main_set)
    chart_scatter(main_set, wide)
    chart_controls(series, base)
    write_results(t, main_set, wide, res, rob)
    print((ROOT / "outputs" / "results.md").read_text())


# ------------------------------------------------------------------ charts
def chart_anatomy(series, a="Cottagecore"):
    s = series[a]
    m, sc = smooth_scale(s)
    me = measures(s)
    x = s.index.to_timestamp()
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.plot(x, s / m.max(), color="#c9dcf5", lw=1.2, label="Monthly views")
    ax.plot(x, sc, color=BLUE, label="3-month average")
    pk = int(np.argmax(sc.values))
    hl = pk + me["half_life"]
    for y, lab in ((0.5, "half of peak"), (0.2, "'dead' line (20%)")):
        ax.axhline(y, color=GRAY, lw=1, ls="--")
        ax.text(x[0], y + 0.02, lab, ha="left", color=INK2, fontsize=9)
    ax.plot([x[pk]], [1], "o", ms=8, color=BLUE, mec="white", mew=2)
    ax.annotate(f"Peak: {x[pk]:%b %Y}", (x[pk], 1), xytext=(12, -4),
                textcoords="offset points", color=INK, fontsize=10)
    ax.plot([x[hl]], [sc.values[hl]], "o", ms=8, color=ORANGE, mec="white", mew=2)
    ax.annotate(f"Three months in a row below half:\n{me['half_life']} months after the peak", (x[hl], sc.values[hl]),
                xytext=(14, 10), textcoords="offset points", color=INK, fontsize=10)
    ax.set_ylim(0, 1.3)
    ax.set_ylabel("Share of peak attention")
    ax.set_title(f"Anatomy of a trend: {a} on Wikipedia")
    ax.legend(frameon=False, loc="upper right", bbox_to_anchor=(1, 0.92))
    fig.text(0, -0.02, SOURCE, fontsize=8, color=INK2)
    fig.savefig(FIG / "1_anatomy_cottagecore.png")
    plt.close(fig)


def chart_small_multiples(series, d):
    d = d.sort_values("peak_year")
    n = len(d)
    cols = 4
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(12, 2.6 * rows), sharex=True, sharey=True)
    axes = np.atleast_2d(axes)
    for ax, (_, r) in zip(axes.flat, d.iterrows()):
        _, sc = smooth_scale(series[r.article])
        pk = int(np.argmax(sc.values))
        xs = np.arange(len(sc)) - pk
        col = ORANGE if r.cohort == EARLY else BLUE
        ax.axhline(0.5, color=GRAY, lw=0.8, ls="--")
        ax.axvline(0, color="#dddddd", lw=0.8)
        ax.plot(xs, sc.values, color=col)
        ax.set_title(f"{nice(r.article)} (peak {r.peak_month[:4]})", fontsize=10, fontweight="normal")
        ax.set_xlim(-48, 60)
        ax.set_ylim(0, 1.08)
    for ax in axes.flat[n:]:
        ax.axis("off")
    fig.supxlabel("Months from peak", color=INK2, fontsize=10)
    fig.supylabel("Share of peak", color=INK2, fontsize=10)
    fig.suptitle("Eight trends, lined up on their peak", x=0.01, y=0.99, ha="left",
                 fontweight="bold", color=INK)
    fig.text(0.01, 0.905, f"Orange: peaked before {SPLIT_YEAR}.  Blue: peaked {SPLIT_YEAR} or later.  Dashed line: half of peak.",
             color=INK2, fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 1, 0.88))
    fig.text(0.01, -0.02, SOURCE, fontsize=8, color=INK2)
    fig.savefig(FIG / "2_small_multiples_aligned_on_peak.png")
    plt.close(fig)


def chart_km(kms, d):
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for c in (EARLY, LATE):
        k = kms[c]
        col = ORANGE if c == EARLY else BLUE
        n = int((d.cohort == c).sum())
        tmax = d[d.cohort == c].half_life.max()
        kk = pd.concat([k, pd.DataFrame({"time": [tmax], "surv": [k.surv.iloc[-1]]})])
        ax.step(kk.time, kk.surv, where="post", color=col, label=f"{c} (n={n})")
        for _, r in d[(d.cohort == c) & (d.half_event == 0)].iterrows():
            sv = k[k.time <= r.half_life].surv.iloc[-1]
            ax.plot(r.half_life, sv, "|", color=col, ms=12, mew=2)
    ax.axhline(0.5, color=GRAY, lw=0.8, ls="--")
    ax.set_xlabel("Months after peak")
    ax.set_ylabel("Share of trends still above half of peak")
    ax.set_ylim(0, 1.05)
    ax.set_title("How long trends stay above half their peak")
    ax.legend(frameon=False)
    fig.text(0, -0.05, "Kaplan-Meier estimate. Tick mark: still above half at the end of the data (censored).\n" + SOURCE,
             fontsize=8, color=INK2)
    fig.savefig(FIG / "3_survival_by_cohort.png")
    plt.close(fig)


def chart_scatter(main_set, wide):
    fig, ax = plt.subplots(figsize=(8.8, 5))
    extra = wide[~wide.article.isin(main_set.article)]
    ax.scatter(extra.peak_year, extra.half_life, s=55, facecolor="white", edgecolor=GRAY, lw=1.5,
               label="Wider set only (sensitivity)", zorder=2)
    for ev, mk, lab in ((1, "o", "Dropped below half"), (0, "^", "Still above half (censored)")):
        g = main_set[main_set.half_event == ev]
        ax.scatter(g.peak_year, g.half_life, s=75, marker=mk,
                   facecolor=BLUE if ev else "white", edgecolor=BLUE, lw=2, label=lab, zorder=3)
    offsets = {"Indie_sleaze": (-62, 6), "Mall_goth": (-20, -14), "Soft_girl": (8, 6)}
    for _, r in pd.concat([main_set, extra]).iterrows():
        ax.annotate(nice(r.article), (r.peak_year, r.half_life), xytext=offsets.get(r.article, (6, 4)),
                    textcoords="offset points", fontsize=8.5, color=INK2)
    ax.set_xlim(2015.8, 2026.2)
    ax.set_xlabel("Year of peak")
    ax.set_ylabel("Months from peak to below half")
    ax.set_title("The newest trends fell fastest, but the pattern is fragile")
    ax.legend(frameon=False, loc="upper right")
    fig.text(0, -0.04, SOURCE, fontsize=8, color=INK2)
    fig.savefig(FIG / "4_halflife_vs_peak_year.png")
    plt.close(fig)


def chart_controls(series, base):
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = base.index.to_timestamp()
    for a in BASELINE_CONTROLS:
        s = series[a]
        v = (s / s["2016-01":"2019-12"].mean()).rolling(3, center=True, min_periods=1).mean()
        ax.plot(s.index.to_timestamp(), v, color="#cfcfcf", lw=1.2)
        ax.text(s.index[-1].to_timestamp(), v.iloc[-1], " " + nice(a), fontsize=8.5,
                color=INK2, va="center")
    ax.plot(x, base, color=INK, lw=2.2, label="Evergreen baseline (average)")
    ax.axhline(1, color=GRAY, lw=0.8, ls="--")
    ax.set_ylim(0, 1.6)
    ax.set_ylabel("Views vs. own 2016-2019 average")
    ax.set_title("Even evergreen styles get fewer Wikipedia views now")
    ax.legend(frameon=False, loc="upper left")
    fig.text(0, -0.04, "Gothic fashion, punk fashion and preppy, each scaled to its own 2016-2019 average.\n" + SOURCE,
             fontsize=8, color=INK2)
    fig.savefig(FIG / "5_evergreen_baseline.png")
    plt.close(fig)


def chart_hook(series, a="Performative_male"):
    s = series[a]
    x = s.index.to_timestamp()
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.set_axisbelow(True)
    ax.grid(axis="x", visible=False)
    ax.bar(x, s.values / 1000, width=22, color=BLUE)
    import matplotlib.dates as mdates
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    ax.set_ylabel("Monthly views (thousands)")
    ax.set_title("'Performative male' on Wikipedia: below half its peak within three months")
    pk = int(np.argmax(s.values))
    ax.annotate(f"{s.values[pk]:,} views\nin {x[pk]:%B %Y}", (x[pk], s.values[pk] / 1000),
                xytext=(18, -10), textcoords="offset points", fontsize=10, color=INK)
    ax.annotate(f"{s.values[-1]:,} in {x[-1]:%b %Y}", (x[-1], s.values[-1] / 1000),
                xytext=(-40, 18), textcoords="offset points", fontsize=10, color=INK)
    fig.text(0, -0.04, "Article created Aug 2025; too short to include in the statistics.\n" + SOURCE,
             fontsize=8, color=INK2)
    fig.savefig(FIG / "0_hook_performative_male.png")
    plt.close(fig)


# ------------------------------------------------------------------ results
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
    (ROOT / "outputs" / "results.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
