"""The citation block in published data files, and the Data API page."""
import importlib.util
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

_spec = importlib.util.spec_from_file_location("stamp_citation", ROOT / "scripts" / "stamp_citation.py")
stamp_citation = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stamp_citation)


def test_citation_block_reads_citation_cff():
    block = stamp_citation.citation_block()
    assert block["text"] == "Source: NEISS-AI (Kumar, 2026), DOI 10.5281/zenodo.23306744"
    assert block["doi"] == "https://doi.org/10.5281/zenodo.23306744"
    assert block["url"] == "https://subash28kumar.github.io/neiss-ai/"
    assert block["license"] == "MIT"


def test_published_files_carry_the_citation():
    block = stamp_citation.citation_block()
    for rel in stamp_citation.FILES:
        data = json.loads((DOCS / rel).read_text(encoding="utf-8"))
        assert data["citation"] == block, rel
        assert next(iter(data)) == "citation", rel


def test_outside_data_and_locked_forecast_are_not_stamped():
    for rel in ("data/forecast_locked.json", "data/state_bike_commute.json",
                "data/state_cyclist_deaths.json", "data/injury_medical_costs.json"):
        data = json.loads((DOCS / rel).read_text(encoding="utf-8"))
        assert "citation" not in data, rel


def test_stamp_keeps_data_and_format(tmp_path):
    docs = tmp_path / "docs"
    (docs / "data").mkdir(parents=True)
    compact = {"a": [1, 2], "b": {"c": True}}
    pretty = {"x": 1}
    (docs / "data" / "records.json").write_text(json.dumps(compact, separators=(",", ":")))
    (docs / "data.json").write_text(json.dumps(pretty, indent=1))
    shutil.copy(ROOT / "CITATION.cff", tmp_path / "CITATION.cff")
    changed = stamp_citation.stamp(docs, tmp_path)
    assert set(changed) == {"data.json", "data/records.json"}
    rec = (docs / "data" / "records.json").read_text()
    assert "\n" not in rec
    rec = json.loads(rec)
    assert rec["a"] == [1, 2] and rec["b"] == {"c": True}
    assert "\n" in (docs / "data.json").read_text()
    assert json.loads((docs / "data.json").read_text())["x"] == 1
    assert stamp_citation.stamp(docs, tmp_path) == []  # running twice changes nothing


def test_api_page_is_linked_and_carries_citation():
    page = (DOCS / "api.html").read_text(encoding="utf-8")
    assert "Source: NEISS-AI (Kumar, 2026), DOI 10.5281/zenodo.23306744" in page
    assert "goatcounter" in page
    assert "use CPSC's figures for e-scooter" in page
    for name in ("data.json", "data/state_estimates.json", "data/records.json", "NEISS-AI_DataPack.xlsx"):
        assert f'href="{name}"' in page
        assert (DOCS / name).exists(), name
    assert 'href="api.html"' in (DOCS / "template.html").read_text(encoding="utf-8")
    assert 'href="api.html"' in (DOCS / "index.html").read_text(encoding="utf-8")
    assert "api.html" in (DOCS / "sitemap.xml").read_text(encoding="utf-8")
