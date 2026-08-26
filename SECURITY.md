# Security policy

## Scope

AI-IDS-Analyzer is an offline/streaming *evaluation* framework for
intrusion-detection research. It is not a production IDS and must not
be deployed as a security control. The full threat model, including
per-risk mitigations, is in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Principal risks for users of this code

| Risk | Where | Practical guidance |
|---|---|---|
| Untrusted PCAP/PCAPNG parsing | dpkt/scapy decode paths (`src/streaming/pipeline.py`, `helpers/`) | treat captures as untrusted input; process unknown captures only in an isolated environment |
| pickle/joblib arbitrary-code execution | `joblib.load` of model bundles (`*.joblib`) | only load bundles you built yourself or whose SHA-256 you verified (`artefacts/external_artifacts_manifest.json`) |
| Untrusted YAML configuration | dataset/run configs | configs are loaded with `yaml.safe_load`-style parsing; still, only run configurations you wrote or reviewed |
| Path traversal | config-driven file paths | run from a dedicated working directory; do not point configs at privileged paths |
| Oversized capture / resource exhaustion | decode + window construction | very large or adversarial captures can exhaust RAM/CPU; bound inputs, use containers/cgroups |
| Malicious model bundle | serialized estimators | same as joblib risk above — checksum before load |
| Dependency vulnerabilities | 158-package pinned environment | see `reports/SBOM.json` and `reports/DEPENDENCY_LICENSES.csv`; audit pins before deployment |
| Unsafe deserialization elsewhere | any pickle-bearing artefact | the shipped recorded artefacts are CSV/JSON only; nothing in `results/` requires unpickling |
| Data poisoning | training on third-party corpora | training data comes from public corpora with known label caveats (docs/DATASETS.md); do not treat trained bundles as production-grade detectors |
| Log/result path disclosure | environment records | shipped records are sanitized (`<VENV>`, `<REPO>`, `measurement-host`); keep this property when contributing new artefacts |

## Reporting a vulnerability

Please report suspected vulnerabilities (e.g., parser memory-safety
issues, deserialization of untrusted model bundles) privately to the
maintainers through the repository's private vulnerability-reporting
channel rather than a public issue.

## Data

The repository contains no credentials and no raw third-party dataset
payloads. Recorded measurement artefacts contain sanitized environment
metadata only.
