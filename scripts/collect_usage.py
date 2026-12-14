"""Collect NEISS-AI usage numbers once a week and keep a permanent history.

Sources (each one is optional; a source that fails is reported and skipped, the rest still run):
  - GitHub:      stars, forks, watchers (public API); 14-day views and clones (needs TRAFFIC_TOKEN)
  - PyPI:        downloads of the `neissai` package (pypistats.org, mirrors excluded)
  - Zenodo:      views and downloads of the NEISS-AI records (all versions)
  - GoatCounter: website visits (needs GOATCOUNTER_TOKEN)

Rows are appended to metrics/usage_history.csv as: date,source,metric,value
GitHub keeps traffic numbers for only 14 days, so saving them weekly is the only way to keep them.

Usage:
  python scripts/collect_usage.py            # fetch and append to the CSV
  python scripts/collect_usage.py --dry-run  # fetch and print only
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = "subash28kumar/neiss-ai"
PYPI_PACKAGE = "neissai"
ZENODO_RECORDS = {
    "software": "23306744",       # NEISS-AI software, all versions (concept record)
    "device_labels": "23550382",  # NEISS-AI device labels dataset
    "robotaxi_dataset": "23461616",
}
GOATCOUNTER_SITE = "https://neiss-ai.goatcounter.com"
GOATCOUNTER_START = "2026-10-01"  # tracking began in October 2026
HISTORY = Path(__file__).resolve().parent.parent / "metrics" / "usage_history.csv"
HEADER = ["date", "source", "metric", "value"]


def fetch_json(url: str, token: str | None = None, timeout: int = 30):
    headers = {"User-Agent": "neissai-usage-bot", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 2:  # rate limited (e.g. pypistats): wait and retry
                time.sleep(30 * (attempt + 1))
                continue
            # Add the service's own error message (never the token) so a failure explains itself.
            try:
                body = exc.read().decode("utf-8", "replace").strip()[:300]
            except Exception:
                body = ""
            path = url.split("?")[0]
            raise urllib.error.URLError(f"HTTP {exc.code} from {path}: {body or exc.reason}") from exc


def github(fetch=fetch_json, env=os.environ):
    rows = []
    token = env.get("GITHUB_TOKEN")
    repo = fetch(f"https://api.github.com/repos/{REPO}", token)
    rows += [("github", "stars", repo["stargazers_count"]),
             ("github", "forks", repo["forks_count"]),
             ("github", "watchers", repo.get("subscribers_count", 0))]
    traffic_token = env.get("TRAFFIC_TOKEN")
    if traffic_token:
        views = fetch(f"https://api.github.com/repos/{REPO}/traffic/views", traffic_token)
        clones = fetch(f"https://api.github.com/repos/{REPO}/traffic/clones", traffic_token)
        rows += [("github", "views_14d", views["count"]),
                 ("github", "unique_visitors_14d", views["uniques"]),
                 ("github", "clones_14d", clones["count"]),
                 ("github", "unique_cloners_14d", clones["uniques"])]
    else:
        print("GitHub traffic skipped: TRAFFIC_TOKEN not set.")
    return rows


def pypi(fetch=fetch_json, env=os.environ):
    recent = fetch(f"https://pypistats.org/api/packages/{PYPI_PACKAGE}/recent")["data"]
    overall = fetch(f"https://pypistats.org/api/packages/{PYPI_PACKAGE}/overall?mirrors=false")["data"]
    total = sum(r["downloads"] for r in overall if r.get("category") == "without_mirrors")
    return [("pypi", "downloads_last_week", recent["last_week"]),
            ("pypi", "downloads_last_month", recent["last_month"]),
            ("pypi", "downloads_last_180d_no_mirrors", total)]


def zenodo(fetch=fetch_json, env=os.environ):
    rows = []
    for name, rec in ZENODO_RECORDS.items():
        stats = fetch(f"https://zenodo.org/api/records/{rec}")["stats"]
        # Zenodo's legacy stats: unique_* = all versions combined; version_unique_* = this version only
        # (checked Dec 10, 2026: every software version reports the same unique_views, 109)
        rows += [("zenodo", f"{name}_views_all_versions", stats["unique_views"]),
                 ("zenodo", f"{name}_downloads_all_versions", stats["unique_downloads"])]
    return rows


def goatcounter(fetch=fetch_json, env=os.environ, today=None):
    token = env.get("GOATCOUNTER_TOKEN")
    if not token:
        print("GoatCounter skipped: GOATCOUNTER_TOKEN not set.")
        return []
    today = today or dt.date.today()
    week_ago = today - dt.timedelta(days=7)
    end = (today + dt.timedelta(days=1)).isoformat()
    all_time = fetch(f"{GOATCOUNTER_SITE}/api/v0/stats/total?start={GOATCOUNTER_START}&end={end}", token)
    last_week = fetch(f"{GOATCOUNTER_SITE}/api/v0/stats/total?start={week_ago.isoformat()}&end={end}", token)
    return [("website", "visits_since_2026-10-01", all_time["total"]),
            ("website", "visits_last_7d", last_week["total"])]


SOURCES = [("GitHub", github), ("PyPI", pypi), ("Zenodo", zenodo), ("GoatCounter", goatcounter)]


def collect(fetch=fetch_json, env=os.environ):
    rows, failed = [], []
    for label, fn in SOURCES:
        try:
            rows += fn(fetch=fetch, env=env)
        except (urllib.error.URLError, KeyError, TypeError, ValueError, OSError) as exc:
            print(f"{label} failed: {exc}")
            failed.append(label)
    return rows, failed


def append(rows, date: str, path: Path = HISTORY):
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(HEADER)
        for source, metric, value in rows:
            w.writerow([date, source, metric, value])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    rows, failed = collect()
    today = dt.date.today().isoformat()
    for r in rows:
        print(today, *r, sep=",")
    if not args.dry_run and rows:
        append(rows, today)
    # exit 1 only if every source failed
    return 1 if len(failed) == len(SOURCES) else 0


if __name__ == "__main__":
    sys.exit(main())
