# Threat model

Scope: risks to *users running this framework*, not the detection
efficacy of the evaluated models (that is the paper's subject).

## Assets

- The analyst's host (code execution, filesystem).
- Integrity of measurement results and recorded artefacts.
- Confidentiality of any private captures the analyst processes.

## Trust boundaries and threats

### 1. Untrusted network captures (primary input boundary)
PCAP/PCAPNG bytes reach dpkt (primary) and scapy (fallback/benchmark)
decoders. Malformed or adversarial captures can trigger parser bugs or
pathological resource use (deep truncation chains, giant frames,
timestamp anomalies).
*Mitigations:* decode is wrapped per-packet (malformed packets are
counted and skipped — the parser benchmark reports these rates);
windows are bounded by flow pruning; process unknown captures in a
container/VM without secrets.

### 2. Serialized model bundles (code-execution boundary)
`joblib.load` executes pickle opcodes; a malicious `.joblib` is
arbitrary code execution. Bundles are not distributed in-repo; the
external manifest records SHA-256 for every bundle of record.
*Mitigations:* load only self-built or checksum-verified bundles;
never load bundles from untrusted sources.

### 3. Configuration files
Dataset/run YAML configures paths, models, and hyperparameters. Parsed
with safe loaders; no object construction from YAML. Config-driven
paths could still point at unintended locations (path traversal by
misconfiguration).
*Mitigations:* repository-relative path resolution; outputs are
created under `outputs/`; review third-party configs before running.

### 4. Resource exhaustion
Open-loop schedules and capture replays can be sized to exhaust CPU
or RAM (e.g., unbounded n_events, giant captures).
*Mitigations:* bounded FIFO queue (tail drop, never grows past
capacity); schedule sizes are explicit config values; run large
campaigns under cgroups/ulimits.

### 5. Dependency supply chain
158 pinned packages (`requirements.lock.txt`); see `reports/SBOM.json`
and `reports/DEPENDENCY_LICENSES.csv`. Pins prevent silent drift; they
also freeze known-vulnerable versions over time.
*Mitigations:* audit pins before any deployment-like use; the pins
exist for measurement reproducibility, not security currency.

### 6. Data poisoning and label defects
Public corpora carry documented label defects and duplication
(docs/DATASETS.md); a model trained on them is a research artefact.
*Mitigation:* do not use shipped/regenerated bundles as production
detectors.

### 7. Information disclosure via artefacts
Environment capture (`src/streaming/envcap.py`) records command lines
and paths. Shipped records are sanitized (`<REPO>`, `<VENV>`,
`measurement-host`). New contributions must preserve this
(`scripts/validate_release.py` gate G4 scans for private paths,
hostnames, and credentials).

## Out of scope

Adversarial evasion of the evaluated detectors, network-level attacks
on a deployed IDS (this is not one), and multi-tenant isolation.
