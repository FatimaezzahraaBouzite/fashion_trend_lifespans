"""Cohort comparison (Kaplan-Meier, log-rank, Cox) and robustness checks."""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.duration.hazard_regression import PHReg
from statsmodels.duration.survfunc import survdiff

from config import EARLY, LATE
from dataset import add_cohort, table
from lifespan import kaplan_meier, km_median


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


def robustness_thresholds(frame, series, sets):
    """Repeat the statistics with other thresholds for "below half"."""
    rob = []
    for thr in (0.4, 0.5, 0.6):
        tt = add_cohort(table(frame, series, half=thr))
        for name, s in sets.items():
            r = survival_stats(tt[tt.article.isin(s.article)])
            rob.append(dict(set=name, threshold=thr, n=r["n"], events=r["events"],
                            km_median_early=r["km_median"].get(EARLY),
                            km_median_late=r["km_median"].get(LATE),
                            cox_hr_per_year=r["cox"][0], cox_p=r["cox"][1]))
    return pd.DataFrame(rob)


def robustness_cohort_split(sets):
    """Move the cohort line (the Cox model needs no line)."""
    def median(d):
        return km_median(kaplan_meier(d.half_life, d.half_event)) if len(d) else np.nan

    spl = []
    for yr in (2021, 2022, 2023, 2024):
        for name, d in sets.items():
            early, late = d[d.peak_year < yr], d[d.peak_year >= yr]
            spl.append(dict(set=name, split=f"before {yr} vs {yr}+",
                            n_early=len(early), n_late=len(late),
                            km_median_early=median(early), km_median_late=median(late)))
    return pd.DataFrame(spl)
