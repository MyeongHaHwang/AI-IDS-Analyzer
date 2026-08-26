# Unresolved blockers (require human decisions — 2026-08-26)

Nothing below is technically fixable by tooling; each item names its
owner. Machine-checkable state: `make validate-release`.

## Blocking public release

~~1. **Authorized LICENSE**~~ — **RESOLVED 2026-08-26**: Apache-2.0
   authorized by the authors/institutions; canonical LICENSE added and
   all metadata surfaces updated (`LICENSING_DECISION_REQUIRED.md`).
   Gates G6/G11 now pass.
2. **Repository creation and push** (authors). URL confirmed:
   <https://github.com/MyeongHaHwang/AI-IDS-Analyzer> (recorded in
   CITATION.cff and README). The repository does not exist yet; per
   the build rules nothing was pushed. After creation, the manuscript
   availability section needs the URL inserted (manuscript side).

## Blocking completeness of the artefact record (not the code release)

3. **External artefact archive** (authors). 145 oversized artefacts
   (127 per-window prediction CSVs + 18 fitted bundles, 1.40 GB) are
   checksummed in `artefacts/external_artifacts_manifest.json` with
   `availability_status: pending`. A Zenodo (or equivalent) deposit
   must be created and the manifest updated with the real URL/DOI —
   never invented.

## Manuscript-side (tracked internally, outside this repository)

4. Corresponding author + contact e-mail, CRediT roles, declaration
   confirmations (internal `FINAL_AUTHOR_INPUT_REQUIRED.md`).

## Environment-limited validations (not author decisions; document only)

5. **Docker**: `NOT RUN: Docker unavailable` on the reference host.
   The Dockerfile encodes the validated commands but the image build
   has never executed.
6. **GitHub Actions CI**: `NOT RUN` — the repository does not exist,
   so `.github/workflows/ci.yml` has never executed; no CI badge is
   shown in the README.
7. **Core coverage measurement caveat**: `verify_artefacts.py` fails
   2 figure-regeneration checks *only when run under coverage
   instrumentation* (plain execution passes); measured coverage totals
   81% for the core modules. Recorded in REPRODUCIBILITY_REPORT.md.
