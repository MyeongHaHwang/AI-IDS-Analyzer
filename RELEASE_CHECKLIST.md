# Release checklist (auditable)

Machine-checkable items are enforced by
`python3 scripts/validate_release.py` (gates G1–G13); each row names
its evidence. Validation log: `REPRODUCIBILITY_REPORT.md`.

## Repository content

- [x] Framework source complete and importing standalone (gate G2) —
      no dependency on the original development tree.
- [x] Streaming harness (causal windows, open-loop producer, bounded
      tail-drop queue, exact accounting, micro-batching, envcap):
      `src/streaming/{pipeline,openloop,train,envcap}.py`,
      `src/evaluation/metric_views.py`.
- [x] Component counts auto-derived, never hand-maintained:
      `metadata/component_inventory.json`
      (`scripts/build_component_inventory.py`, gate G12) — matches the
      manuscript's stated counts (13 classifiers + 1 extension = 14
      backends; 44 flow features).
- [x] Experiment runners for every published artefact class
      (`docs/EXPERIMENTS.md`); dataset preparation dispatcher
      (`scripts/prepare_dataset.py`).
- [x] Recorded artefacts of record under `results/`, `reports/`,
      `runs/`, `configs/` — full inventory and counts in
      `artefacts/release_manifest.json` (auto-generated).
- [x] Published-results registry + generated result-to-artefact map +
      claim-evidence matrix
      (`results/published_results_registry.json`,
      `artefacts/RESULT_TO_ARTEFACT_MAP.md`,
      `reports/CLAIM_EVIDENCE_MATRIX.{csv,json}`).
- [x] Oversized artefacts recorded with per-file SHA-256 and
      regeneration commands, no invented archive URL/DOI
      (`artefacts/external_artifacts_manifest.json`, status pending).
- [x] Invalidated artefacts excluded; validators fail on reappearance.
- [x] Synthetic test data generator; no third-party data rows.
- [x] Published outputs of record exposed under `paper_outputs/`
      (tables, figures, `values/values.json`), copy-verified from the
      checksummed expected outputs (gate G12).

## Hygiene (gates G4/G5)

- [x] No `/home/<user>` paths, usernames, hostnames, credentials,
      tokens, private keys, or e-mail addresses.
- [x] No IDE metadata, caches, logs, or backup archives.
- [x] No file above GitHub's 100 MB limit.
- [x] `.gitignore` keeps shipped result CSVs tracked and outputs/,
      caches, coverage data ignored.

## Environments and provenance

- [x] Pinned lock (`requirements.lock.txt`) + consistent direct pins
      (gate G3 cross-checks every pin).
- [x] Host baseline vs canonical run records distinguished:
      `environment/host_baseline.json` (default 20-thread pools) vs
      `environment/canonical_run_example.json` (in-run observed:
      threads=1, single-core affinity, schedule hash, seed) — gate
      G12 re-derives both from recorded data.
- [x] SBOM + dependency license inventory
      (`reports/SBOM.json`, `reports/DEPENDENCY_LICENSES.csv`;
      method + limitations in `scripts/build_sbom.py`).
- [x] Dockerfile present; **not executed** (Docker unavailable on the
      reference host — recorded as NOT RUN, never claimed).
- [ ] CI run green — **pending**: repository not created; workflow has
      never executed; no badge shown.

## Validation (see REPRODUCIBILITY_REPORT.md for the executed log)

- [x] Static gates G1 (syntax), G2 (imports), G3 (configs), G4
      (hygiene), G5 (sizes), G7 (README links), G13 (manifest-count
      consistency; no hand-written artefact counts in prose).
- [x] Invariant suites: causal windows, submission identities,
      streaming/queue/reproducibility extras (gate G8).
- [x] Smoke profile — dataset-free, outputs only under `outputs/smoke/`
      (gate G9).
- [x] Artefact verification — tables byte-identical, full-precision
      values identical, figures regenerated from checksummed source
      data, full manifest verified (gate G10).
- [x] Derived metadata current (gate G12).
- [x] Core-module coverage measured and reported (81% total; per-file
      figures and caveats in REPRODUCIBILITY_REPORT.md).
- [x] Clean-copy simulation in a path containing spaces.

## Blocking items for publication (human decisions — see
## reports/UNRESOLVED_BLOCKERS.md)

- [x] **LICENSE** — Apache-2.0, authorized 2026-08-26
      (`reports/LICENSING_DECISION_REQUIRED.md`). Canonical text,
      byte-identical to <https://www.apache.org/licenses/LICENSE-2.0.txt>.
      Gates G6/G11 now pass.
- [ ] **Create and push the repository** at the confirmed URL
      (github.com/MyeongHaHwang/AI-IDS-Analyzer), then insert the URL
      into the manuscript availability section.
- [ ] **External artefact archive** — deposit the artefacts listed in
      `artefacts/external_artifacts_manifest.json` and record the real
      URL/DOI there.
- [ ] Manuscript author items (corresponding author, CRediT,
      declarations).

**Status: BLOCKED for public release** until the boxes above are
checked by the authors; every machine-checkable technical gate passes.
