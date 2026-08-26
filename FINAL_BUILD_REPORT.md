# Final build report — github_v2 public release candidate

- **Build date**: 2026-08-26
- **Builder**: automated release-engineering session (audit trail:
  `reports/SOURCE_INVENTORY.md`, `reports/PAPER_REPOSITORY_CROSSWALK.md`)
- **Final verdict**: **READY FOR LOCAL REVIEW** (see §17)

## 1. Code copied / recovered

Baseline: the v1 release candidate (`../github/`, treated read-only)
was copied verbatim — it had already been validated standalone
(2026-08-16/17) and contains the framework, the streaming harness
(`src/streaming/{pipeline,openloop,train,envcap}.py`,
`src/evaluation/metric_views.py`), all recorded artefacts, and the
validation tooling. Nothing further needed recovery from the
development tree (`../code/`) except **checksums** of the oversized
artefacts of record (145 files, 1.40 GB — never copied, only hashed
into `artefacts/external_artifacts_manifest.json`).

## 2. Authoritative-source rationale

`reports/SOURCE_INVENTORY.md`. Summary: no divergent same-name
implementations exist; the v1 tree is the sanitized, gate-validated
image of the exact code that produced the recorded artefacts
(registry-hash-verified), and the manuscript-side script snapshots are
checksummed copies of these same scripts. Zero conflicts required
arbitration.

## 3. Directory structure created

As in `README.md` §"Repository structure". New vs v1: `reports/`
(audit + matrices + SBOM), `metadata/` (auto component inventory),
`paper_outputs/` (published tables/figures/values of record),
`examples/synthetic_smoke/`, `environment/{host_baseline,
canonical_run_example}.json`, `artefacts/external_artifacts_manifest.json`,
`data/README.md`, six new docs (ARCHITECTURE, DEPLOYMENT, EXTENDING,
TECH_TRANSFER, THREAT_MODEL, CITATION_AND_CONTRIBUTORS), seven new
scripts (`build_component_inventory`, `build_claim_evidence_matrix`,
`build_environment_records`, `build_external_artifacts_manifest`,
`build_paper_outputs`, `build_sbom`, `prepare_dataset`), one new test
suite (`tests/test_streaming_extras.py`, 26 checks).

## 4. Paper ↔ repository discrepancies found

(details: `reports/PAPER_REPOSITORY_CROSSWALK.md`)

1. README (v1) claimed **43** flow features; paper and registry say 44.
2. README (v1) and docs hardcoded checksum-manifest file counts
   (3,161/3,162), already stale.
3. `docs/DATASETS.md` referenced a non-existent
   `scripts/prepare_dataset.py`.
4. CHANGELOG claimed "61 packet/flow features" (actual: 18+44 = 62).
5. Framework core did not import in a direct-requirements environment
   (eager keras import) — contradicting the README's claim that
   `requirements.txt` covers the verification path.
6. Dead notebook-era imports (`IPython`, `six`) in
   `algorithms/decision_tree.py`.

## 5. Discrepancies resolved

All six above: counts auto-derived (`metadata/component_inventory.json`,
gate G12 cross-checks against the manuscript's stated numbers: 13
classifiers + 1 Anomaly Transformer extension = 14 backends, 44 flow
features — **repository matches the paper exactly, no blocker**);
hardcoded counts removed and gate G13 now rejects them;
`prepare_dataset.py` implemented and tested; lazy algorithm registry
(all 14 backends still register in the full environment — verified);
dead imports removed. No experimental value changed anywhere:
`make verify-artefacts` confirms 30/30 tables byte-identical and
297/297 values identical after every change.

## 6. Discrepancies NOT resolved (human decisions)

`reports/UNRESOLVED_BLOCKERS.md`: (1) authorized LICENSE (gates
G6/G11 fail by design); (2) repository creation/push at the confirmed
URL github.com/MyeongHaHwang/AI-IDS-Analyzer + manuscript URL
insertion; (3) external artefact archive (manifest `pending`, no
URL/DOI invented); (4) manuscript author items (corresponding author,
CRediT, declarations).

## 7–8. Commands executed and exit codes

Full log with results: `REPRODUCIBILITY_REPORT.md`. Key exits:
`make test` 0 · `make smoke` 0 · `make verify-artefacts` 0 ·
`scripts/reproduce_paper.py --dry-run` 0 ·
`sha256sum -c artefacts/checksums.sha256` 0 ·
`make validate-release` **1** (13/15 — G6/G11 license-only, by design)
· `download_data.py unsw-mg24` / `prepare_dataset.py mirai` **2**
(manual-acquisition signal, as designed). All of the above were also
run in a fresh direct-requirements virtualenv inside a clean copy in a
path containing spaces, with identical outcomes.

## 9. Tests

52 invariant checks in three suites (11 causal + 15 recorded-artefact
+ 26 streaming/queue/reproducibility), all PASS in both environments.
Core-module line coverage 81% (openloop 92%, pipeline 78%,
verify 74–76%) with method and caveats recorded.

## 10. Checksums

`artefacts/checksums.sha256` (3,171 lines, count auto-recorded and
gate-checked) fully verified twice (reference env + clean copy).
Registry: 20 artefact hashes verified. External artefacts: 145
files hashed from the sources of record.

## 11. Tables/figures regenerated

All 30 publication items (11 main + 19 supplement): tables
byte-identical, values identical, 3 data-driven figures regenerated
from checksummed source data. `reports/CLAIM_EVIDENCE_MATRIX.csv`
maps each to artefact + generator + checksum + method.

## 12. CI and Docker

Both **NOT RUN** — GitHub repository does not exist (workflow never
executed; no badge shown) and Docker is unavailable on the reference
host (`NOT RUN: Docker unavailable`). Neither is claimed as validated.

## 13. Excluded content and reasons

Raw third-party datasets (~48 GB — provider licenses; acquisition +
checksums shipped instead); per-window prediction CSVs and fitted
model bundles (GitHub size limits — hashed in the external manifest);
invalidated artefacts (excluded by audit; validators fail on
reappearance); development-only files, caches, coverage data
(hygiene). SBOM and dependency licenses ship but are excluded from the
*measurement-artefact* checksum manifest (environment-derived;
rationale in `scripts/make_release_manifest.py`).

## 14. License / contributor blockers

License: state "authorization unconfirmed" —
`reports/LICENSING_DECISION_REQUIRED.md`; no license invented; all
metadata surfaces consistently say "not yet licensed". Contributors:
CITATION.cff authors are **identical** to the paper's six authors — no
divergence; documented in `docs/CITATION_AND_CONTRIBUTORS.md`.

## 15. Technology-transfer readiness

Technically transfer-ready, legally blocked:
`reports/TECH_TRANSFER_READINESS.md` (assessment + acceptance tests
AT-01…AT-10, all executed and passing on 2026-08-26),
`docs/TECH_TRANSFER.md`, `docs/DEPLOYMENT.md`, `docs/EXTENDING.md`,
`reports/SBOM.json`, `reports/DEPENDENCY_LICENSES.csv` (158
components, 156 with license metadata).

## 16. Human decisions needed before GitHub publication

1. Authorize and add the LICENSE (then follow the checklist in
   `reports/LICENSING_DECISION_REQUIRED.md`; expect
   `make validate-release` 15/15).
2. Create `github.com/MyeongHaHwang/AI-IDS-Analyzer`, push, confirm CI
   goes green, insert the URL into the manuscript availability
   section.
3. Deposit the external artefacts and record the real URL/DOI in
   `artefacts/external_artifacts_manifest.json`.
4. Complete manuscript author items.

## 17. Final verdict

**READY FOR LOCAL REVIEW.**
Not `READY FOR PUBLIC RELEASE`: gates G6/G11 (license) fail by design
and the repository/archive do not exist yet. Everything
machine-checkable passes, in both the reference environment and a
fresh direct-requirements environment in a path with spaces. The
original `github/`, `code/`, and `paper/` trees were not modified; no
push, release, or upload was performed.

## Addendum (2026-08-26, post-build)

The license blocker of §6/§16 was resolved the same day: Apache-2.0
was authorized by the authors' institutions; the canonical LICENSE
was added and all metadata surfaces updated
(`reports/LICENSING_DECISION_REQUIRED.md` records the decision).
`make validate-release` now passes **15/15** (verified in two
consecutive runs). Subprocess-based gates additionally retry
signal-killed runs to tolerate the reference host's sporadic native
warm-up SIGSEGV (documented in docs/TROUBLESHOOTING.md); genuine
failures (positive exit codes) are never retried. Remaining blockers:
repository push, external artefact archive, manuscript author items.
