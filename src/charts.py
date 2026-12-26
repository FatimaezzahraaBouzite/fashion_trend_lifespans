"""The six figures, saved to outputs/figures/."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from config import BASELINE_CONTROLS, EARLY, FIG, LATE, SPLIT_YEAR  # noqa: E402
from dataset import nice  # noqa: E402
from lifespan import measures, smooth_scale  # noqa: E402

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


def chart_hook(series, a="Performative_male"):
    s = series[a]
    x = s.index.to_timestamp()
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.set_axisbelow(True)
    ax.grid(axis="x", visible=False)
    ax.bar(x, s.values / 1000, width=22, color=BLUE)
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
