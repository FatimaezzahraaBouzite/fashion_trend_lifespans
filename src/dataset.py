"""Load the data, measure every trend and decide which ones are included."""
import pandas as pd

from config import (BASELINE_CONTROLS, DATA, EARLY, LATE, MAX_FIRST_SHARE, MIN_AFTER_PEAK,
                    MIN_FOLLOWUP_MAIN, MIN_MONTHS, MIN_PEAK, MIN_PEAK_POS, SPLIT_YEAR)
from lifespan import measures


def nice(a):
    return a.replace("_", " ").replace(" (subculture)", "").replace(
        " (contemporary subculture)", "").replace(" aesthetic", "")


def load():
    frame = pd.read_csv(DATA / "trend_frame.csv", encoding="utf-8")
    pv = pd.read_csv(DATA / "wikipedia_pageviews_monthly.csv", encoding="utf-8")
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


def cohort(y):
    return EARLY if y < SPLIT_YEAR else LATE


def add_cohort(t):
    t["cohort"] = t.peak_year.map(lambda y: cohort(y) if pd.notna(y) else None)
    return t
