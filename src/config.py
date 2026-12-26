"""Paths, inclusion rules and cohort labels shared by the whole analysis."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "outputs"
FIG, TAB = OUT / "figures", OUT / "tables"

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

EARLY, LATE = f"Peaked before {SPLIT_YEAR}", f"Peaked {SPLIT_YEAR} or later"
