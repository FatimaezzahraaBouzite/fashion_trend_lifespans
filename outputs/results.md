# Results

Trends in the frame: 31; with pageview data: 30.
Main set (pre-registered rules, plus at least 3 months after the peak): 8 trends.
Wide set (sensitivity, chosen after the main rules): 10 trends.

## Measures

| Trend | Set | Peak | Peak views/month | Rise (mo) | Months to below half | Width at half (mo) | Share of peak 12 mo later | 24 mo later |
|---|---|---|---|---|---|---|---|---|
| Seapunk | wide only | 2016-05 | 15,465 |  | 11 | 21 | 42% | 44% |
| Athleisure | main | 2017-10 | 19,636 | 26 | 80 | 88 | 75% | 89% |
| Chav | wide only | 2020-08 | 80,607 |  | 21 | 9 | 53% | 49% |
| Cottagecore | main | 2020-08 | 52,825 | 3 | 15 | 17 | 61% | 43% |
| Dark academia | main | 2022-10 | 31,169 | 27 | 30 | 55 | 86% | 76% |
| Goblincore | main | 2022-11 | 16,255 | 15 | 19 | 20 | 63% | 44% |
| Gorpcore | main | 2024-01 | 22,630 | 8 | 26 | 29 | 67% | 53% |
| Indie sleaze | main | 2024-09 | 24,520 | 11 | 6 | 8 | 54% | 54% |
| Scene | main | 2024-09 | 22,062 |  | 24+ (still above) | 86 | 76% | 70% |
| Mall goth | main | 2024-11 | 16,627 |  | 3 | 14 | 46% | 47% |
| Soft girl | wide only | 2025-01 | 6,508 |  | 5 | 11 | 40% |  |

## Tests

**Main set** (n = 8: 4 peaked before 2023, 4 peaked 2023 or later; 7 dropped below half)

- Kaplan-Meier median months to below half: peaked before 2023 = 19.0, peaked 2023 or later = 6.0.
- Log-rank test: chi2 = 0.86, p = 0.35.
- Cox model: hazard ratio per later peak year = 1.41 (95% CI 0.83 to 2.41), p = 0.21. HR > 1 means later trends fade faster.
- Trends that dropped below half (n = 7): log(months) changes by -0.32 per peak year (p = 0.05).
- Share of peak left 12 months after the peak (n = 8): median 69% (peaked before 2023) vs 60% (peaked 2023 or later); Spearman rho with peak year = -0.44, p = 0.27.
- Share of peak left 24 months after the peak (n = 8): median 60% (peaked before 2023) vs 53% (peaked 2023 or later).
- 'Dead' (below 20% of peak for 6+ months): Cottagecore.

**Wide set** (n = 10: 5 peaked before 2023, 5 peaked 2023 or later; 9 dropped below half)

- Kaplan-Meier median months to below half: peaked before 2023 = 21.0, peaked 2023 or later = 6.0.
- Log-rank test: chi2 = 1.09, p = 0.30.
- Cox model: hazard ratio per later peak year = 1.17 (95% CI 0.86 to 1.59), p = 0.33. HR > 1 means later trends fade faster.
- Trends that dropped below half (n = 9): log(months) changes by -0.18 per peak year (p = 0.13).
- Share of peak left 12 months after the peak (n = 10): median 63% (peaked before 2023) vs 54% (peaked 2023 or later); Spearman rho with peak year = -0.22, p = 0.53.
- Share of peak left 24 months after the peak (n = 9): median 49% (peaked before 2023) vs 53% (peaked 2023 or later).
- 'Dead' (below 20% of peak for 6+ months): none.

**Main set, platform-adjusted (divided by evergreen baseline)** (n = 8: 4 peaked before 2023, 4 peaked 2023 or later; 4 dropped below half)

- Kaplan-Meier median months to below half: peaked before 2023 = 20.0, peaked 2023 or later = 5.0.
- Log-rank test: chi2 = 0.08, p = 0.77.
- Cox model: hazard ratio per later peak year = 1.16 (95% CI 0.66 to 2.04), p = 0.62. HR > 1 means later trends fade faster.
- Trends that dropped below half (n = 4): log(months) changes by -0.32 per peak year (p = 0.11).
- Share of peak left 12 months after the peak (n = 6): median 69% (peaked before 2023) vs 63% (peaked 2023 or later); Spearman rho with peak year = -0.26, p = 0.62.
- Share of peak left 24 months after the peak (n = 6): median 59% (peaked before 2023) vs 77% (peaked 2023 or later).
- 'Dead' (below 20% of peak for 6+ months): none.

## Platform check

Evergreen baseline (gothic, punk, preppy) in 2026 = 0.70x its 2016-2019 average.

## Robustness: threshold for 'below half'

| set   |   threshold |   n |   events |   km_median_early |   km_median_late |   cox_hr_per_year |   cox_p |
|:------|------------:|----:|---------:|------------------:|-----------------:|------------------:|--------:|
| main  |         0.4 |   8 |        4 |                39 |              nan |              2.37 |    0.22 |
| wide  |         0.4 |  10 |        6 |                39 |              nan |              1.08 |    0.71 |
| main  |         0.5 |   8 |        7 |                19 |                6 |              1.41 |    0.21 |
| wide  |         0.5 |  10 |        9 |                21 |                6 |              1.17 |    0.33 |
| main  |         0.6 |   8 |        7 |                13 |                3 |              1.36 |    0.22 |
| wide  |         0.6 |  10 |        9 |                10 |                4 |              1.14 |    0.35 |

## Robustness: where the cohort line is drawn

| set   | split                |   n_early |   n_late |   km_median_early |   km_median_late |
|:------|:---------------------|----------:|---------:|------------------:|-----------------:|
| main  | before 2021 vs 2021+ |         2 |        6 |                15 |               19 |
| wide  | before 2021 vs 2021+ |         3 |        7 |                21 |               19 |
| main  | before 2022 vs 2022+ |         2 |        6 |                15 |               19 |
| wide  | before 2022 vs 2022+ |         3 |        7 |                21 |               19 |
| main  | before 2023 vs 2023+ |         4 |        4 |                19 |                6 |
| wide  | before 2023 vs 2023+ |         5 |        5 |                21 |                6 |
| main  | before 2024 vs 2024+ |         4 |        4 |                19 |                6 |
| wide  | before 2024 vs 2024+ |         5 |        5 |                21 |                6 |

## Exclusions from the main set

| Trend | Reason |
|---|---|
| Country bohemian style | peak below 3,000 views |
| E-girl and e-boy subculture | fewer than 36 months of data |
| Genderless fashion in Japan | already at >=50% of peak in first month |
| Health Goth | peak below 3,000 views |
| Seapunk | already at >=50% of peak in first month (in wide set) |
| Shamate | peak below 3,000 views |
| Soft girl | fewer than 36 months of data (in wide set) |
| Soft grunge | peak below 3,000 views |
| VSCO girl | already at >=50% of peak in first month |
| Chav | already at >=50% of peak in first month (in wide set) |
| Normcore | already at >=50% of peak in first month |
| Hipster | already at >=50% of peak in first month |
| Coquette | fewer than 36 months of data |
| Guochao | peak below 3,000 views |
| Jirai-kei and ryōsan-gata fashion | fewer than 36 months of data |
| Brazilcore | no pageview data |
| Clean girl | peak is the latest month, no follow-up yet |
| Kidcore | peak below 3,000 views |
| Light academia | peak below 3,000 views |
| Regencycore | peak below 3,000 views |
| Y2K | fewer than 36 months of data |
| Older brother core | peak below 3,000 views |
| Performative male | fewer than 36 months of data |
