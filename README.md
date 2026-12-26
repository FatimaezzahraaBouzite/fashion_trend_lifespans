# Do fashion trends die faster now?

Code and data for the first issue of my newsletter: a look at how long named fashion
trends (cottagecore, gorpcore, indie sleaze, mall goth...) hold people's attention, and
whether the newer ones fade faster than the older ones.

**Short answer: not clearly.** The newest trends (peaked 2023 or later) dropped below half
of their peak attention faster, but they kept a long tail of interest, the result flips if
you draw the cohort line a year earlier, and with eight trends nothing is statistically
significant. Part of any "fading" is also that Wikipedia itself gets fewer views on these
topics than it used to.

![Survival by cohort](outputs/figures/3_survival_by_cohort.png)

## Question

For each trend, how many months does it take after its peak to fall below half of peak
attention (and stay there)? Is that time shorter for trends that peaked more recently?

## Data sources and credits

- **Wikipedia pageviews**, from the Wikimedia REST API (per-article, English Wikipedia,
  all access, human traffic only, monthly, July 2015 to November 2026). Wikimedia pageview
  data is released under **CC0**. Snapshot taken on Dec 24, 2026:
  `data/wikipedia_pageviews_monthly.csv`.
- **Google Trends** was part of the plan but could not be pulled for this issue (the
  request was rate-limited). `src/fetch_wikipedia.py` and the measures in `src/lifespan.py`
  work on any monthly series, so Google Trends CSV exports can be added later. If you use
  Google Trends data, credit it as "Data source: Google Trends".

Pageviews measure **attention, not purchases**. A trend that people stop looking up can
still be on store shelves, and the reverse.

## Which trends, and why

`data/trend_frame.csv` lists the trends, chosen *before* looking at any curves:

- **Trends (31):** every named dress style, aesthetic or subculture in the Wikipedia
  categories *2010s fashion*, *2020s fashion*, *2020s fads and trends* and the first page
  of *2010s fads and trends* (read Dec 24, 2026). Brands, retailers, people, single
  garments, products, events and internet aesthetics that are not about clothes
  (dreamcore, weirdcore, Frutiger Aero, corecore) were left out.
- **Evergreen controls:** styles established before 2000. Gothic fashion, punk fashion
  and preppy have usable histories and form the "evergreen baseline". Streetwear was
  pulled too. Grunge (fashion) only has its own article since 2026 and Hip-hop fashion was
  a redirect until December 2024, so both are left out of the baseline. Western wear,
  heavy metal fashion, cybergoth and thrift store chic were not pulled for this issue.

### Inclusion rules (set before analysis)

A trend is in the **main set** if:

1. its peak month has at least 3,000 views,
2. its article has at least 36 months of data, and
3. its first month of data is below 50% of its peak (otherwise the article was created
   mid-trend, or the trend peaked before July 2015, and its rise and peak are not seen),
4. plus at least 3 months of data after the peak (added so a trend whose peak is the
   latest month, which only applied to clean girl, is not counted).

That leaves **8 trends**: athleisure, cottagecore, dark academia, goblincore, gorpcore,
indie sleaze, scene and mall goth. A **wide set** (a sensitivity check chosen after the
main rules) drops rule 3 and instead asks for a peak at least 6 months into the data and
12+ months of data after it; it adds seapunk, chav and soft girl. Every exclusion and its
reason is listed at the end of `outputs/results.md`.

## Measures

Each series is smoothed with a centred 3-month average and scaled to its own peak.

| Measure | Definition |
|---|---|
| Months to below half ("half-life") | months from the peak until attention is below 50% of peak for 3 months in a row |
| Width at half peak | months at or above 50% of peak, in the run that contains the peak |
| Rise time | months from the last month below 25% of peak to the peak |
| Death | below 20% of peak for 6 months in a row |
| Share of peak kept | smoothed attention 12 and 24 months after the peak, as a share of peak |

Trends that have not yet dropped below half are **censored**, not dropped: the comparison
uses Kaplan-Meier curves, a log-rank test and a Cox model with peak year as a continuous
variable (so the Cox result does not depend on where the cohort line is drawn).
Robustness checks: 40% and 60% thresholds, the wide set, four cohort splits, and every
trend divided by the evergreen baseline to remove the platform-wide decline.

## Results

Full output: [`outputs/results.md`](outputs/results.md). Tables: `outputs/tables/`.

| | Peaked before 2023 (4) | Peaked 2023 or later (4) |
|---|---|---|
| Median months to below half (Kaplan-Meier) | 19 | 6 |
| Median share of peak kept after 12 months | 69% | 60% |
| Median share of peak kept after 24 months | 60% | 53% |

- Cox model: hazard ratio 1.41 per later peak year (95% CI 0.83 to 2.41, p = 0.21).
  Log-rank p = 0.35. Not significant.
- Splitting at 2022 instead of 2023 flips the medians (15 vs 19 months): the gap comes
  from two 2024 trends, indie sleaze (6 months) and mall goth (3 months).
- Those two had sharp one-month spikes and then settled at about half of peak; two
  years on they still keep 54% and 47% of peak attention. Only cottagecore has "died"
  (below 20% of peak for 6 months, about five and a half years after its 2020 peak).
- The evergreen baseline in 2026 is 0.70x its 2016-2019 level: Wikipedia views on these
  topics are falling across the board.

## Figures

| File | What it shows |
|---|---|
| `0_hook_performative_male.png` | "Performative male": 87,751 views in Sept 2025, below half by December (not in the stats: too new) |
| `1_anatomy_cottagecore.png` | How the measures are read off one curve |
| `2_small_multiples_aligned_on_peak.png` | The eight main-set trends lined up on their peak |
| `3_survival_by_cohort.png` | Kaplan-Meier curves by cohort |
| `4_halflife_vs_peak_year.png` | Months to below half against peak year |
| `5_evergreen_baseline.png` | The evergreen baseline (gothic, punk, preppy) |

## Limits

- Eight trends is a small sample. Treat every number here as a description, not a law.
- Wikipedia data starts in July 2015, so this compares late-2010s and 2020s trends, not
  the 2000s or earlier.
- Article creation, renames and redirects shape the series (VSCO girl, Y2K, e-girl,
  hip-hop fashion and grunge all show this). Rules 2 and 3 above are there to catch it.
- The test that only uses trends which already dropped below half (log months vs peak
  year) leans toward "faster now", because slow recent trends have not had time to drop.
  The Kaplan-Meier and Cox results handle that through censoring.
- Wikipedia attention is not the whole internet: TikTok, Pinterest and search may move
  differently, and fewer people now look things up on Wikipedia.

## Code layout

| File | What it does |
|---|---|
| `src/run_analysis.py` | Entry point: runs every step in order |
| `src/config.py` | Paths, inclusion rules, cohort line |
| `src/dataset.py` | Loads the data, measures each trend, applies the inclusion rules |
| `src/lifespan.py` | Lifespan measures and the Kaplan-Meier estimate |
| `src/survival.py` | Cohort statistics and robustness checks |
| `src/charts.py` | The figures |
| `src/report.py` | Writes `outputs/results.md` |
| `src/fetch_wikipedia.py` | Optional: refreshes the pageview data |

## Reproduce

```bash
pip install -r requirements.txt
python src/run_analysis.py          # uses the snapshot in data/
# optional: refresh the data first (needs internet access to wikimedia.org)
python src/fetch_wikipedia.py --contact "you@example.com" --end 2026113000
```

Note on the snapshot: the environment that built this repo could not reach wikimedia.org
directly, so the monthly numbers were read from the same Wikimedia REST API endpoint that
`fetch_wikipedia.py` calls, in a browser, and copied into the CSV. Running the fetch script
yourself is the best check: it should give the same numbers for past months, give or take
small revisions Wikimedia makes to recent data.
