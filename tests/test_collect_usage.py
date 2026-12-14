import csv
import datetime as dt
import importlib.util
import urllib.error
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "collect_usage", Path(__file__).resolve().parent.parent / "scripts" / "collect_usage.py")
cu = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cu)

FAKE = {
    "https://api.github.com/repos/subash28kumar/neiss-ai": {"stargazers_count": 3, "forks_count": 1, "subscribers_count": 2},
    "https://api.github.com/repos/subash28kumar/neiss-ai/traffic/views": {"count": 11, "uniques": 5},
    "https://api.github.com/repos/subash28kumar/neiss-ai/traffic/clones": {"count": 268, "uniques": 142},
    "https://pypistats.org/api/packages/neissai/recent": {"data": {"last_day": 1, "last_week": 7, "last_month": 30}},
    "https://pypistats.org/api/packages/neissai/overall?mirrors=false": {"data": [
        {"category": "without_mirrors", "date": "2026-12-01", "downloads": 10},
        {"category": "without_mirrors", "date": "2026-12-02", "downloads": 5}]},
}
for rec in cu.ZENODO_RECORDS.values():
    FAKE[f"https://zenodo.org/api/records/{rec}"] = {"stats": {"unique_views": 100, "unique_downloads": 20, "version_unique_views": 12, "version_unique_downloads": 1}}


def fake_fetch(url, token=None, timeout=30):
    if "goatcounter" in url:
        assert token == "gc"
        return {"total": 900 if "2026-10-01" in url else 40}
    if url not in FAKE:
        raise urllib.error.URLError(f"no fake for {url}")
    return FAKE[url]


def test_collect_all_sources():
    rows, failed = cu.collect(fetch=fake_fetch, env={"TRAFFIC_TOKEN": "t", "GOATCOUNTER_TOKEN": "gc"})
    d = {(s, m): v for s, m, v in rows}
    assert failed == []
    assert d[("github", "stars")] == 3 and d[("github", "unique_visitors_14d")] == 5
    assert d[("pypi", "downloads_last_week")] == 7 and d[("pypi", "downloads_last_180d_no_mirrors")] == 15
    assert d[("zenodo", "software_views_all_versions")] == 100
    assert d[("website", "visits_since_2026-10-01")] == 900 and d[("website", "visits_last_7d")] == 40


def test_optional_tokens_skip_cleanly():
    rows, failed = cu.collect(fetch=fake_fetch, env={})
    metrics = {m for _, m, _ in rows}
    assert failed == []
    assert "views_14d" not in metrics and "visits_last_7d" not in metrics
    assert "stars" in metrics and "downloads_last_week" in metrics


def test_one_source_failing_does_not_stop_others():
    def broken(url, token=None, timeout=30):
        if "zenodo" in url:
            raise urllib.error.URLError("down")
        return fake_fetch(url, token, timeout)
    rows, failed = cu.collect(fetch=broken, env={})
    assert failed == ["Zenodo"]
    assert any(s == "pypi" for s, _, _ in rows)


def test_append_writes_header_once(tmp_path):
    p = tmp_path / "metrics" / "usage_history.csv"
    cu.append([("github", "stars", 0)], "2026-12-14", p)
    cu.append([("github", "stars", 1)], "2026-12-21", p)
    rows = list(csv.reader(p.open()))
    assert rows[0] == cu.HEADER and len(rows) == 3 and rows[2] == ["2026-12-21", "github", "stars", "1"]


def test_http_error_shows_service_message_not_token(monkeypatch):
    import io

    def fake_urlopen(req, timeout=30):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b'{"error":"not found"}'))
    monkeypatch.setattr(cu.urllib.request, "urlopen", fake_urlopen)
    try:
        cu.fetch_json("https://example.goatcounter.com/api/v0/stats/total?start=2026-10-01", token="secret-token")
    except urllib.error.URLError as exc:
        msg = str(exc)
        assert "HTTP 404" in msg and '"error":"not found"' in msg
        assert "secret-token" not in msg and "start=" not in msg
    else:
        raise AssertionError("expected URLError")
