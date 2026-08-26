#!/usr/bin/env python3
"""Generate a CycloneDX-style SBOM and a dependency license inventory.

Method (documented limitation): no dedicated SBOM tool (syft,
cyclonedx-py) is assumed to be installed. Instead the SBOM is produced
deterministically from ``requirements.lock.txt`` (the environment of
record), enriched with license metadata read via
``importlib.metadata`` from the active environment when the installed
version matches the lock. Packages not installed locally are still
listed from the lock, with ``license: unknown (not installed)``.

Outputs:
  reports/SBOM.json                (CycloneDX 1.5 JSON, minimal fields)
  reports/DEPENDENCY_LICENSES.csv  (name, version, license, source)
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOCK = REPO / "requirements.lock.txt"


def _license_of(name: str, version: str) -> tuple[str, str]:
    try:
        from importlib.metadata import metadata, version as iv
    except ImportError:  # pragma: no cover
        return "unknown (no importlib.metadata)", "lock-only"
    try:
        if iv(name) != version:
            return f"unknown (installed {iv(name)} != lock)", "lock-only"
        md = metadata(name)
    except Exception:
        return "unknown (not installed)", "lock-only"
    lic = md.get("License-Expression") or ""
    if not lic:
        lic = (md.get("License") or "").splitlines()[0][:120] if md.get("License") else ""
    if not lic or lic.upper() == "UNKNOWN":
        for c in md.get_all("Classifier") or []:
            if c.startswith("License ::"):
                lic = c.split("::")[-1].strip()
                break
    return (lic or "unknown"), "importlib.metadata"


def main() -> int:
    pins = []
    for line in LOCK.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"([A-Za-z0-9_.\-]+)==([^ ;]+)", line)
        if m:
            pins.append((m.group(1), m.group(2)))
    rows, components = [], []
    for name, ver in sorted(pins, key=lambda t: t[0].lower()):
        lic, src = _license_of(name, ver)
        rows.append({"name": name, "version": ver,
                     "license": lic, "license_source": src})
        comp = {"type": "library", "name": name, "version": ver,
                "purl": f"pkg:pypi/{name.lower()}@{ver}"}
        if not lic.startswith("unknown"):
            comp["licenses"] = [{"license": {"name": lic}}]
        components.append(comp)

    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {"type": "application", "name": "AI-IDS-Analyzer",
                          "version": "1.0.0"},
            "properties": [
                {"name": "generation_method",
                 "value": "deterministic from requirements.lock.txt + "
                          "importlib.metadata (see scripts/build_sbom.py "
                          "docstring for limitations)"},
            ],
        },
        "components": components,
    }
    outdir = REPO / "reports"
    (outdir / "SBOM.json").write_text(json.dumps(sbom, indent=1) + "\n")
    with open(outdir / "DEPENDENCY_LICENSES.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["name", "version", "license",
                                          "license_source"])
        w.writeheader()
        w.writerows(rows)
    unknown = sum(1 for r in rows if r["license"].startswith("unknown"))
    print(f"[sbom] {len(rows)} components -> reports/SBOM.json, "
          f"reports/DEPENDENCY_LICENSES.csv ({unknown} without local "
          f"license metadata)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
