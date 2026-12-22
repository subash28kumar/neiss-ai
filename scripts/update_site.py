"""Rebuild the website data from NEISS files.

    python scripts/update_site.py --data-dir data --years 2019-2025 [--download]

Steps: (optionally) download the CPSC annual files, label devices with NEISS-AI, write
docs/data.json (overview), docs/data/records.json and docs/data/stories.json (web app),
and rebuild docs/index.html. Used by the GitHub Actions refresh workflow.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import neissai  # noqa: E402
from neissai.export import export_web_data  # noqa: E402
from neissai.learn import apply_human_memory  # noqa: E402
import pandas as pd  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data-dir", default="data")
ap.add_argument("--years", default="2019-2025")
ap.add_argument("--download", action="store_true", help="try to download missing files from CPSC first")
ap.add_argument("--force", action="store_true", help="rebuild even if there is no new year (e.g. after a model change)")
a = ap.parse_args()

years = neissai.parse_years(a.years)
if a.download:
    for y in years:
        try:
            neissai.download([y], a.data_dir)
            print(f"downloaded or found neiss{y}")
        except RuntimeError as exc:
            print(f"WARNING: {exc}")
data_dir = Path(a.data_dir)
available = [y for y in years if data_dir.exists() and any(str(y) in p.name for p in data_dir.glob("*neiss*"))]
published = ROOT / "docs" / "data" / "records.json"
required = json.loads(published.read_text())["years"] if published.exists() else []
missing = [y for y in required if y not in available]
if not available or missing:
    # Never publish fewer years than the site already shows (e.g. if a download failed).
    print(f"::warning::Skipping update: missing NEISS files for {missing or years}. "
          "If CPSC changed its download links, update DOWNLOAD_URL in src/neissai/io.py.")
    sys.exit(0)
if max(available) <= max(required or [0]) and published.exists() and not a.force:
    print(f"No new year of data (latest available {max(available)}); site unchanged.")
    sys.exit(0)

df = neissai.read_neiss(a.data_dir, available)
df = neissai.add_outcomes(neissai.label_devices(df))
mm = df["device"].isin(neissai.DEVICES)
by = neissai.national_estimates(df, by=["year", "device"], where=mm)
age = neissai.national_estimates(df, by=["year", "device", "age_group"],
                                 where=mm & df["age_group"].notna() & df["device"].isin(["E-bike", "E-scooter"]))
df["month"] = pd.to_datetime(df["Treatment_Date"], errors="coerce").dt.month
month = neissai.national_estimates(df, by=["year", "month", "device"],
                                   where=mm & df["month"].notna() & df["device"].isin(["E-bike", "E-scooter", "Bicycle"]))
df = neissai.add_ebike_type(df)
df = apply_human_memory(df)  # trusted human answers (validation/learning); no change while memory is empty
etype = neissai.national_estimates(df, by=["year", "ebike_type"], where=df["device"] == "E-bike")
hosp = neissai.shares(df, "hospitalized", by=["device", "age_group"],
                      where=mm & df["age_group"].notna() & df["device"].isin(["E-bike", "E-scooter", "Bicycle"]))


def rows(d, cols):
    return [{**{c: (int(r[c]) if c == "year" else r[c]) for c in cols}, "est": round(r.estimate), "lo": round(r.ci_low),
             "hi": round(r.ci_high), "n": int(r.records), "unstable": bool(r.unstable)} for _, r in d.iterrows()]


today = dt.date.today().isoformat()
overview = {"updated": today, "source": f"CPSC NEISS annual files {min(available)}-{max(available)}",
            "version": neissai.__version__, "by_device": rows(by, ["year", "device"]),
            "by_age": rows(age, ["year", "device", "age_group"]),
            "by_month": [{"year": int(r.year), "month": int(r.month), "device": r.device, "est": round(r.estimate),
                          "lo": round(r.ci_low), "hi": round(r.ci_high), "n": int(r.records), "unstable": bool(r.unstable)}
                         for r in month.itertuples()],
            "by_ebike_type": [{"year": int(r.year), "type": r.ebike_type, "est": round(r.estimate), "lo": round(r.ci_low),
                               "hi": round(r.ci_high), "n": int(r.records), "unstable": bool(r.unstable)}
                              for r in etype.itertuples()],
            "hospitalized": [{"device": r.device, "age_group": r.age_group, "share": round(r.share, 4), "lo": round(r.ci_low, 4),
                              "hi": round(r.ci_high, 4), "n": int(r.records)} for _, r in hosp.iterrows()]}
docs = ROOT / "docs"
(docs / "data.json").write_text(json.dumps(overview, indent=1))
info = export_web_data(df, docs / "data", today, neissai.__version__)
# Hazard Watch: rescan every product code with the new year (skipped if it fails, so the
# rest of the refresh still publishes).
try:
    from neissai.hazards import update_site_hazards
    hz = update_site_hazards(df, docs / "data" / "hazards")
    print(f"Hazard Watch updated for {hz['year']}: {len(hz['signals'])} ED-visit signals.")
except Exception as exc:  # pragma: no cover - keep the main refresh working
    print(f"::warning::Hazard Watch not updated: {exc}")
# "How NEISS-AI reads a story": real e-bike stories read by the tool's own rules (skipped with a
# warning if it fails, so the rest of the refresh still publishes).
try:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("build_explainer", ROOT / "scripts" / "build_explainer.py")
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    print("Story explainer written:", _mod.build())
except Exception as exc:  # pragma: no cover - keep the main refresh working
    print(f"::warning::Story explainer not updated: {exc}")
# Forecast (with back-test and the locked next-year forecast), age-adjusted state estimates and the
# one-page state briefs. Each is skipped with a warning if it fails, so the rest still publishes.
for _name, _fn in (("build_forecast", "main"), ("build_state_estimates", "main"), ("build_state_briefs", "main"), ("build_state_benchmarks", "main"), ("build_state_pages", "main"), ("build_fact_sheet", "main")):
    try:
        import importlib.util
        import sys as _sys
        _spec = importlib.util.spec_from_file_location(_name, ROOT / "scripts" / f"{_name}.py")
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        _argv, _sys.argv = _sys.argv, [_name]
        try:
            getattr(_mod, _fn)()
        finally:
            _sys.argv = _argv
    except Exception as exc:  # pragma: no cover - keep the main refresh working
        print(f"::warning::{_name} not updated: {exc}")
# Data pack: the same numbers as one Excel file with the citation on every sheet (emailed to people who
# ask for it). Skipped with a warning if it fails, so the rest of the refresh still publishes.
try:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("build_data_pack", ROOT / "scripts" / "build_data_pack.py")
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    print("Data pack written:", _mod.build())
except Exception as exc:  # pragma: no cover - keep the main refresh working
    print(f"::warning::Data pack not updated: {exc}")
# Citation block in every published NEISS-AI data file, so the source line travels with the numbers.
try:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("stamp_citation", ROOT / "scripts" / "stamp_citation.py")
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    print("Citation added to:", ", ".join(_mod.stamp()) or "nothing")
except Exception as exc:  # pragma: no cover - keep the main refresh working
    print(f"::warning::Citation not added to data files: {exc}")
html = (docs / "template.html").read_text().replace("/*DATA*/null", (docs / "data.json").read_text())
(docs / "index.html").write_text(html)
print(f"Site data updated for {min(available)}-{max(available)}: {info['records']:,} records.")
