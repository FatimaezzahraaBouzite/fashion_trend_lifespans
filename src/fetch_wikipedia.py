"""Download monthly Wikipedia pageviews for every article in data/trend_frame.csv.

Source: Wikimedia REST API (pageviews per article), English Wikipedia,
all-access, agent=user (human traffic only), monthly, July 2015 onward.
Wikimedia pageview data is released under CC0.

Usage:
    python src/fetch_wikipedia.py --end 2026113000 --contact "you@example.com"

Wikimedia asks API clients to send a descriptive User-Agent with a way to
contact you; pass your own contact with --contact.
"""
import argparse
import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
       "en.wikipedia/all-access/user/{article}/monthly/{start}/{end}")


def fetch(article, start, end, ua):
    url = API.format(article=urllib.parse.quote(article, safe=""), start=start, end=end)
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            items = json.load(r)["items"]
    except urllib.error.HTTPError as e:
        if e.code == 404:  # no data for this title in the window
            return []
        raise
    return [(article, f"{i['timestamp'][:4]}-{i['timestamp'][4:6]}", i["views"]) for i in items]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2015070100")
    p.add_argument("--end", default="2026113000")
    p.add_argument("--contact", required=True, help="email or URL for the User-Agent")
    p.add_argument("--out", default=str(ROOT / "data" / "wikipedia_pageviews_monthly.csv"))
    a = p.parse_args()
    ua = f"fashion-trend-lifespans/1.0 ({a.contact})"
    frame = list(csv.DictReader(open(ROOT / "data" / "trend_frame.csv", encoding="utf-8")))
    rows = []
    for f in frame:
        got = fetch(f["article"], a.start, a.end, ua)
        print(f"{f['article']}: {len(got)} months")
        rows += got
        time.sleep(0.5)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["article", "timestamp", "views"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
