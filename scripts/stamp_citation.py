"""Add a "citation" block to every NEISS-AI data file the website publishes.

Anyone who downloads a data file (for example docs/data.json) gets the source line with the numbers,
so the citation travels with the data. Reads the DOI, version and URLs from CITATION.cff, so they stay
in one place.

Only NEISS-AI's own outputs are stamped. Files that hold outside data (Census, FARS, medical costs)
keep their own sources, the locked forecast stays unchanged, and list-shaped files are skipped.

Run after the site data is rebuilt (scripts/update_site.py and the outside-data refresh call it):

    python scripts/stamp_citation.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

# NEISS-AI's own outputs, relative to docs/. Each is a JSON object at the top level.
FILES = (
    "data.json",
    "data/records.json",
    "data/explain.json",
    "data/forecast.json",
    "data/state_estimates.json",
    "data/hazards/summary.json",
)


def _cff_value(text: str, key: str) -> str:
    m = re.search(rf"^{key}:\s*\"?([^\"\n]+)\"?\s*$", text, flags=re.M)
    return m.group(1).strip() if m else ""


def citation_block(root: Path = ROOT) -> dict:
    cff = (root / "CITATION.cff").read_text(encoding="utf-8")
    doi = _cff_value(cff, "doi")
    version = _cff_value(cff, "version")
    year = _cff_value(cff, "date-released")[:4]
    return {
        "text": f"Source: NEISS-AI (Kumar, {year}), DOI {doi}",
        "full": (f"Kumar S. NEISS-AI: AI-assisted national injury estimates from NEISS emergency department "
                 f"narratives. Version {version}. {year}. doi:{doi}"),
        "doi": f"https://doi.org/{doi}",
        "url": _cff_value(cff, "url"),
        "code": _cff_value(cff, "repository-code"),
        "license": _cff_value(cff, "license"),
        "data_source": "US Consumer Product Safety Commission, National Electronic Injury Surveillance System (NEISS)",
        "note": "Please keep this source line with any numbers you share.",
    }


def stamp(docs: Path = DOCS, root: Path = ROOT) -> list[str]:
    """Write the citation block into each file. Returns the files changed."""
    block = citation_block(root)
    changed = []
    for rel in FILES:
        path = docs / rel
        if not path.exists():
            continue
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("citation") == block:
            continue
        data = {"citation": block, **{k: v for k, v in data.items() if k != "citation"}}
        compact = "\n" not in raw.strip()
        out = json.dumps(data, separators=(",", ":")) if compact else json.dumps(data, indent=1)
        path.write_text(out, encoding="utf-8")
        changed.append(rel)
    return changed


def main() -> None:
    changed = stamp()
    print("Citation added to:", ", ".join(changed) if changed else "nothing (already up to date)")


if __name__ == "__main__":
    main()
