#!/usr/bin/env python3
"""Assemble the sanitized validation artifact (revision 2, §12) under
results/cn_revision/artifacts/ and the result MANIFEST.json.

Included: causal builder + open-loop scheduler + accounting + metric
definitions + invariant tests + example config + synthetic test trace
generator + table scripts + environment + instructions. Excluded (and
listed): datasets, framework core, credentials — nothing
institution-sensitive is copied.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
REV = CODE / "results" / "cn_revision"
ART = REV / "artifacts"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def main() -> int:
    ART.mkdir(exist_ok=True)
    files = [
        ("src/streaming/pipeline.py", "causal window builder + bounded queue"),
        ("src/streaming/openloop.py", "open-loop scheduler + exact accounting"),
        ("src/streaming/envcap.py", "environment capture"),
        ("src/evaluation/metric_views.py", "metric definitions"),
        ("tests/test_causal_windows.py", "invariant tests"),
        ("scripts/run_cn_rev_cell.py", "cell runner"),
        ("scripts/run_cn_rev_grid.py", "grid orchestrator"),
        ("scripts/run_cn_rev_causal_ablation.py", "causal ablation"),
        ("scripts/aggregate_cn_rev.py", "aggregation + schedule-hash check"),
        ("scripts/derive_cn_rev_claims.py", "headline-claim derivation"),
        ("scripts/generate_cn_rev_tables.py", "table/figure generation"),
    ]
    manifest = {"generated": time.strftime("%FT%T"), "git": None,
                "files": {}, "results": {}}
    for rel, why in files:
        src = CODE / rel
        dst = ART / "code" / Path(rel).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        manifest["files"][rel] = {"sha256_16": sha(src), "purpose": why}

    # synthetic metadata-safe test trace: generated, not copied from data
    gen = ART / "code" / "make_synth_trace.py"
    gen.write_text('''#!/usr/bin/env python3
"""Generate a tiny synthetic pcap (RFC5737 addresses) for exercising the
causal builder and open-loop scheduler without any restricted data."""
import struct, random, sys
random.seed(7)
GH = struct.pack("<IHHiIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1)
def pkt(ts, sport, dport, size=60):
    eth = b"\\x00"*12 + b"\\x08\\x00"
    ip = bytes([0x45,0,0,40,0,0,0,0,64,6,0,0,192,0,2,1,192,0,2,2])
    tcp = struct.pack(">HHIIBBHHH", sport, dport, 0,0, 5<<4, 0x10, 1024,0,0)
    d = eth+ip+tcp
    sec, usec = int(ts), int((ts-int(ts))*1e6)
    return struct.pack("<IIII", sec, usec, len(d), len(d)) + d
with open(sys.argv[1] if len(sys.argv)>1 else "synth.pcap","wb") as f:
    f.write(GH)
    t=0.0
    for i in range(2000):
        t += random.expovariate(200)
        f.write(pkt(t, 1000+(i%7), 80))
print("wrote synth.pcap")
''')

    env = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                         capture_output=True, text=True)
    (ART / "environment.lock.txt").write_text(env.stdout)
    shutil.copy2(REV / "environment/host_env.json", ART / "host_env.json")

    example = {
        "name": "example-cell", "dataset": "mirai", "model": "xgboost",
        "rate": 2000, "queue_capacity": 1024, "batch_size": 32,
        "batch_timeout_ms": 5.0, "repeat": 0, "seed": 42}
    (ART / "example_config.json").write_text(json.dumps(example, indent=1))

    # results referenced by the manuscript
    for rel in ("processed/causal_ablation.csv",
                "processed/causal_window_audit.json",
                "processed/openloop_runs.csv",
                "processed/openloop_aggregate.csv",
                "processed/headline_claims.json",
                "processed/mg24_provenance.json",
                "validation/causal_window_tests.json",
                "validation/schedule_hash_check.json"):
        p = REV / rel
        if p.exists():
            dst = ART / "results" / Path(rel).name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
            manifest["results"][rel] = sha(p)

    (ART / "README.md").write_text("""\
# AI-IDS-Analyzer — sanitized validation artifact (Computer Networks rev. 2)

Reproducibility classes used in the paper:
- fully reproducible: the causal-builder invariant tests and the
  open-loop scheduler/accounting on the included synthetic trace
  (python3 code/make_synth_trace.py; python3 code/test_causal_windows.py)
- artifact-verifiable: every manuscript number regenerates from the
  CSV/JSON files in results/ via code/generate_cn_rev_tables.py and
  code/derive_cn_rev_claims.py
- unavailable: framework core and datasets (institutional restriction;
  datasets are public from their original sources)

No restricted data, credentials, private addresses, or
institution-sensitive information is included.
""")
    (REV / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
    n = sum(1 for _ in ART.rglob("*") if _.is_file())
    print(f"[artifact] {n} files; MANIFEST.json written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
