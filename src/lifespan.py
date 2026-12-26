"""Trend lifespan measures on a monthly attention series.

Every series is smoothed with a centred 3-month moving average and scaled to
its own smoothed peak (peak = 1.0). All durations are in months.
"""
import numpy as np
import pandas as pd


def smooth_scale(views: pd.Series):
    """Return (smoothed, scaled) for a monthly series indexed by Period."""
    m = views.rolling(3, center=True, min_periods=1).mean()
    return m, m / m.max()


def _first_sustained_below(s, start, thr, run):
    """First index t > start where s[t:t+run] are all below thr, or None."""
    n = len(s)
    for t in range(start + 1, n - run + 1):
        if np.all(s[t:t + run] < thr):
            return t
    return None


def measures(views: pd.Series, half=0.5, rise_from=0.25, death=0.2,
             half_run=3, death_run=6):
    """Compute lifecycle measures for one trend.

    half_life   months from peak until attention drops below `half` of peak
                and stays there for `half_run` months (event flag + censoring)
    width       months at or above `half` of peak (the run containing the peak)
    rise        months from the last month below `rise_from` of peak to the peak
    death_time  months from peak until attention stays below `death` of peak
                for `death_run` months
    keep_12/24  share of peak attention 12 / 24 months after the peak
    """
    raw = views.values.astype(float)
    sm, sc = smooth_scale(views)
    s = sc.values
    # n = len(s)
    pk = int(np.argmax(s))
    out = dict(first_month=str(views.index[0]), last_month=str(views.index[-1]),
               n_months=n, peak_month=str(views.index[pk]),
               peak_year=views.index[pk].year + (views.index[pk].month - 1) / 12,
               raw_peak=int(raw.max()), smoothed_peak=float(sm.max()),
               first_share=float(s[0]), months_after_peak=n - 1 - pk)

    # decay half-life (survival-style: event or censored)
    t = _first_sustained_below(s, pk, half, half_run)
    if t is None:
        out.update(half_event=0, half_life=max(n - half_run - pk, 0))
    else:
        out.update(half_event=1, half_life=t - pk)

    # width at half peak: contiguous run containing the peak
    lo = pk
    while lo > 0 and s[lo - 1] >= half:
        lo -= 1
    hi = pk
    while hi < n - 1 and s[hi + 1] >= half:
        hi += 1
    out.update(width=hi - lo + 1, width_left_censored=int(lo == 0),
               width_right_censored=int(hi == n - 1))

    # rise time
    below = np.where(s[:pk] < rise_from)[0]
    out["rise"] = float(pk - below[-1]) if len(below) else np.nan

    # death
    d = _first_sustained_below(s, pk, death, death_run)
    if d is None:
        out.update(death_event=0, death_time=max(n - death_run - pk, 0))
    else:
        out.update(death_event=1, death_time=d - pk)

    for k in (12, 24):
        out[f"keep_{k}"] = float(s[pk + k]) if pk + k < n else np.nan
    return out


def kaplan_meier(durations, events):
    """Kaplan-Meier survival estimate. Returns DataFrame(time, at_risk, events, surv)."""
    d = np.asarray(durations, float)
    e = np.asarray(events, int)
    times = np.unique(d[e == 1])
    rows, s = [(0.0, len(d), 0, 1.0)], 1.0
    for t in times:
        at_risk = int(np.sum(d >= t))
        ev = int(np.sum((d == t) & (e == 1)))
        s *= 1 - ev / at_risk
        rows.append((t, at_risk, ev, s))
    return pd.DataFrame(rows, columns=["time", "at_risk", "events", "surv"])


def km_median(km):
    hit = km[km.surv <= 0.5]
    return float(hit.time.iloc[0]) if len(hit) else np.nan
