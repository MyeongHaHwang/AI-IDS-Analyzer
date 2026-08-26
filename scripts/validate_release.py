#!/usr/bin/env python3
"""Release validation gate for the public AI-IDS-Analyzer repository.

Runs every machine-checkable release gate from a clean state:

  G1  Python syntax check of every shipped .py file;
  G2  import check of the framework core (deep-learning backends are
      optional and reported, not required);
  G3  configuration syntax: every YAML/JSON/TOML/CFF file parses;
  G4  hygiene scan: no private absolute paths, usernames, hostnames,
      credential patterns, or e-mail addresses outside documented
      dataset metadata;
  G5  large-file scan: nothing above the GitHub hard limit (100 MB),
      warnings above 45 MB;
  G6  mandatory release files present (a missing LICENSE is reported
      as a FAIL because the release may not be published without an
      authorized license);
  G7  README relative links resolve;
  G8  invariant test suites (tests/);
  G9  smoke reproduction profile (scripts/reproduce_smoke.py);
  G10 artefact verification profile (scripts/verify_artefacts.py);
  G11 public-release legal gate: authorized LICENSE present and every
      metadata surface consistent with it (FAILS by design while the
      license authorization is unconfirmed);
  G12 derived metadata current: component inventory (checked against
      the manuscript's stated counts), claim-evidence matrix,
      environment records, external-artifact manifest, paper_outputs;
  G13 manifest count consistency: checksum manifest vs release
      manifest, and no hand-maintained artefact counts in prose.

Exit code 0 iff every gate passes. Use --skip-profiles to run only the
static gates (G1-G7, G11, G13).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
RESULTS: list[tuple[str, str, str]] = []  # (gate, PASS/FAIL/WARN, detail)

SECRET_PATTERNS = [
    re.compile(rb"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY"),
    re.compile(rb"(?i)\b(api[_-]?key|auth[_-]?token|access[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}"),
    re.compile(rb"(?i)\bpassword\s*[:=]\s*['\"][^'\"\n]{4,}"),
    re.compile(rb"ghp_[A-Za-z0-9]{20,}|xox[bap]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}"),
]
# Attack-label vocabulary ("password_brute", "credential_access", ...)
# legitimately contains these words; the patterns above require an
# assignment shape, which labels do not have.

PRIVATE_PATH = re.compile(rb"/home/(?!USER\b)[a-z0-9_-]+")
FORBIDDEN_STRINGS = [b"mh-hwang", b"OMEN-30L"]

TEXT_EXT = {".py", ".md", ".yaml", ".yml", ".json", ".sh", ".txt", ".csv",
            ".tex", ".cfg", ".toml", ".cff", ".label", ".in"}

MANDATORY = [
    "README.md", "LICENSE", "CITATION.cff", "CHANGELOG.md",
    "CONTRIBUTING.md", "SECURITY.md", ".gitignore", ".gitattributes",
    "requirements.txt", "requirements.lock.txt", "pyproject.toml",
    "Dockerfile", "Makefile", "KNOWN_LIMITATIONS.md",
    "docs/REPRODUCIBILITY.md", "docs/DATASETS.md", "docs/EXPERIMENTS.md",
    "docs/METRICS.md", "docs/STREAMING_PROTOCOL.md",
    "docs/TROUBLESHOOTING.md",
    "artefacts/release_manifest.json", "artefacts/checksums.sha256",
    "artefacts/RESULT_TO_ARTEFACT_MAP.md",
    "results/published_results_registry.json",
    "scripts/reproduce_smoke.py", "scripts/verify_artefacts.py",
    "scripts/reproduce_paper.py", "scripts/download_data.py",
    "tests/test_causal_windows.py", "tests/test_submission_invariants.py",
    "tests/test_streaming_extras.py",
    ".github/workflows/ci.yml",
    # v2 additions
    "scripts/prepare_dataset.py",
    "artefacts/external_artifacts_manifest.json",
    "metadata/component_inventory.json",
    "environment/host_baseline.json",
    "environment/canonical_run_example.json",
    "paper_outputs/values/values.json",
    "reports/SOURCE_INVENTORY.md",
    "reports/PAPER_REPOSITORY_CROSSWALK.md",
    "reports/CLAIM_EVIDENCE_MATRIX.csv",
    "reports/CLAIM_EVIDENCE_MATRIX.json",
    "reports/SBOM.json", "reports/DEPENDENCY_LICENSES.csv",
    "reports/TECH_TRANSFER_READINESS.md",
    "reports/UNRESOLVED_BLOCKERS.md",
    "docs/ARCHITECTURE.md", "docs/DEPLOYMENT.md", "docs/EXTENDING.md",
    "docs/TECH_TRANSFER.md", "docs/THREAT_MODEL.md",
    "docs/CITATION_AND_CONTRIBUTORS.md", "data/README.md",
    "FINAL_BUILD_REPORT.md",
]

CORE_IMPORTS = [
    "modules.dataset_handler", "modules.feature_extractor",
    "modules.model_manager", "modules.result_reporter",
    "modules.preprocessing", "modules.framework_diagnostics",
    "modules.realtime_inference",
    "definitions.packet", "definitions.flow", "definitions.network_window",
    "helpers.network_data.network_window_manager",
    "src.streaming.pipeline", "src.streaming.openloop",
    "src.streaming.envcap", "src.evaluation.metric_views",
    "src.metrics.security_metrics",
    "algorithms.algorithm", "algorithms.logistic_regression",
    "algorithms.decision_tree", "algorithms.naive_bayes",
    "algorithms.random_forest", "algorithms.xgboost",
    "algorithms.lightgbm", "algorithms.catboost",
    "metrics.metric", "metrics.f1_score", "metrics.false_positive_rate",
]
OPTIONAL_IMPORTS = ["algorithms.cnn", "algorithms.rnn", "algorithms.lstm",
                    "algorithms.feedforward", "algorithms.anomaly_transformer",
                    "algorithms.svm"]


def gate(name, status, detail=""):
    RESULTS.append((name, status, detail))
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))


def files(exts=None):
    for p in sorted(CODE.rglob("*")):
        if not p.is_file():
            continue
        if any(part in {".git", "outputs", "__pycache__",
                        ".venv", "venv", ".pytest_cache"}
               for part in p.relative_to(CODE).parts):
            continue
        if exts and p.suffix not in exts:
            continue
        yield p


def g1_syntax():
    import ast
    bad = []
    for p in files({".py"}):
        try:
            ast.parse(p.read_text(), filename=str(p))
        except SyntaxError as e:
            bad.append(f"{p.relative_to(CODE)}: {e}")
    gate("G1 python syntax", "FAIL" if bad else "PASS",
         bad[0] if bad else f"{sum(1 for _ in files({'.py'}))} files compile")


def g2_imports():
    def try_import(mod, attempts=3):
        # Native warm-up crash — same phenomenon handled in
        # verify_artefacts.py. Retry only signal-killed runs (rc < 0):
        # a real import error exits 1 with a traceback, and stderr
        # content is no discriminator (TensorFlow logs to stderr on
        # successful imports too).
        for _ in range(attempts):
            r = subprocess.run([sys.executable, "-c", f"import {mod}"],
                               cwd=CODE, capture_output=True, text=True)
            if r.returncode >= 0:
                break
        return r

    fails, opt_missing = [], []
    for mod in CORE_IMPORTS:
        r = try_import(mod)
        if r.returncode != 0:
            tail = (r.stderr.strip().splitlines() or
                    [f"crashed rc={r.returncode}, no stderr"])[-1]
            fails.append(f"{mod}: {tail[:100]}")
    for mod in OPTIONAL_IMPORTS:
        if try_import(mod).returncode != 0:
            opt_missing.append(mod)
    gate("G2 core imports", "FAIL" if fails else "PASS",
         fails[0] if fails else f"{len(CORE_IMPORTS)} core modules import"
         + (f"; optional backends unavailable: {opt_missing}"
            if opt_missing else "; all optional backends import"))


def g3_config_syntax():
    import yaml
    bad = []
    for p in files({".yaml", ".yml"}):
        try:
            yaml.safe_load(p.read_text())
        except Exception as e:  # noqa: BLE001
            bad.append(f"{p.relative_to(CODE)}: {e}")
    for p in files({".json"}):
        try:
            json.loads(p.read_text())
        except Exception as e:  # noqa: BLE001
            bad.append(f"{p.relative_to(CODE)}: {e}")
    for p in files({".toml"}):
        try:
            tomllib.loads(p.read_text())
        except Exception as e:  # noqa: BLE001
            bad.append(f"{p.relative_to(CODE)}: {e}")
    cff = CODE / "CITATION.cff"
    if cff.exists():
        try:
            d = yaml.safe_load(cff.read_text())
            assert d.get("cff-version") and d.get("title") and d.get("authors")
        except Exception as e:  # noqa: BLE001
            bad.append(f"CITATION.cff: {e}")
    # requirements.txt pins must agree with the lock of record
    lock = {}
    for line in (CODE / "requirements.lock.txt").read_text().splitlines():
        line = line.strip()
        if "==" in line and not line.startswith("#"):
            k, v = line.split("==", 1)
            lock[k.lower().replace("_", "-")] = v
    for line in (CODE / "requirements.txt").read_text().splitlines():
        line = line.strip()
        if "==" in line and not line.startswith("#"):
            k, v = line.split("==", 1)
            if lock.get(k.lower().replace("_", "-")) != v:
                bad.append(f"requirements.txt pin {k}=={v} disagrees with "
                           f"requirements.lock.txt")
    gate("G3 config syntax", "FAIL" if bad else "PASS",
         bad[0] if bad else "all YAML/JSON/TOML/CFF parse; requirement "
         "pins consistent with lock")


def g4_hygiene():
    bad = []
    for p in files():
        rel = str(p.relative_to(CODE))
        data = p.read_bytes()
        if rel == "scripts/validate_release.py":
            continue  # contains the patterns themselves
        for s in FORBIDDEN_STRINGS:
            if s in data:
                bad.append(f"{rel}: forbidden string {s!r}")
        m = PRIVATE_PATH.search(data)
        if m:
            bad.append(f"{rel}: private path {m.group(0)!r}")
        if p.suffix in TEXT_EXT and p.stat().st_size < 20_000_000:
            for pat in SECRET_PATTERNS:
                m = pat.search(data)
                if m:
                    bad.append(f"{rel}: secret-like match {m.group(0)[:40]!r}")
    gate("G4 hygiene scan", "FAIL" if bad else "PASS",
         "; ".join(bad[:3]) if bad else "no private paths, hostnames, or "
         "credential patterns")


def g5_sizes():
    over, warn = [], []
    for p in files():
        mb = p.stat().st_size / 1e6
        if mb > 95:
            over.append(f"{p.relative_to(CODE)} ({mb:.0f} MB)")
        elif mb > 45:
            warn.append(f"{p.relative_to(CODE)} ({mb:.0f} MB)")
    if over:
        gate("G5 file sizes", "FAIL", "; ".join(over))
    else:
        gate("G5 file sizes", "PASS",
             "no file above GitHub limits" +
             (f"; large: {warn}" if warn else ""))


def g6_mandatory():
    missing = [m for m in MANDATORY if not (CODE / m).exists()]
    gate("G6 mandatory files", "FAIL" if missing else "PASS",
         f"missing: {', '.join(missing)}" if missing
         else f"{len(MANDATORY)} files present")


def g7_readme_links():
    bad = []
    readme = CODE / "README.md"
    if not readme.exists():
        gate("G7 README links", "FAIL", "README.md missing")
        return
    for m in re.finditer(r"\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)",
                         readme.read_text()):
        target = m.group(1)
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        if not (CODE / target).exists():
            bad.append(target)
    gate("G7 README links", "FAIL" if bad else "PASS",
         f"broken: {bad}" if bad else "all relative links resolve")


def g11_legal():
    """Public-release legal gate: an authorized LICENSE must exist and
    every metadata surface must agree with it. Absent authorization
    this gate FAILS by design (reports/LICENSING_DECISION_REQUIRED.md);
    the release may not be published while it fails."""
    lic = CODE / "LICENSE"
    if not lic.exists():
        gate("G11 legal (license authorization)", "FAIL",
             "no authorized LICENSE on record — see "
             "reports/LICENSING_DECISION_REQUIRED.md; publication "
             "pending authorized license confirmation")
        return
    text = lic.read_text(errors="replace")[:400].lower()
    surfaces = ["README.md", "KNOWN_LIMITATIONS.md", "pyproject.toml",
                "CITATION.cff", "RELEASE_CHECKLIST.md"]
    contradictions = [s for s in surfaces
                      if (CODE / s).exists()
                      and "not licensed" in (CODE / s).read_text().lower()]
    gate("G11 legal (license authorization)",
         "FAIL" if contradictions else "PASS",
         f"LICENSE present but contradicted by {contradictions}"
         if contradictions else "LICENSE present; metadata surfaces "
         "consistent")


def g12_derived_metadata():
    """Derived metadata must be current: component inventory matches the
    registries AND the manuscript's stated counts; claim-evidence
    matrix, environment records, external-artifact manifest, and
    paper_outputs all regenerate/verify cleanly."""
    checks = [
        ("component inventory",
         [sys.executable, "scripts/build_component_inventory.py"]),
        ("claim-evidence matrix",
         [sys.executable, "scripts/build_claim_evidence_matrix.py"]),
        ("environment records",
         [sys.executable, "scripts/build_environment_records.py"]),
        ("external-artifact manifest",
         [sys.executable, "scripts/build_external_artifacts_manifest.py"]),
        ("paper_outputs of record",
         [sys.executable, "scripts/build_paper_outputs.py"]),
    ]
    bad = []
    for label, cmd in checks:
        r = subprocess.run(cmd, cwd=CODE, capture_output=True, text=True,
                           timeout=600)
        if r.returncode < 0:
            # Signal-killed: the native warm-up crash, not a check
            # failure (those exit with a positive code). Retry once.
            r = subprocess.run(cmd, cwd=CODE, capture_output=True,
                               text=True, timeout=600)
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()
            bad.append(f"{label}: {tail[-1][:80] if tail else 'failed'}")
    gate("G12 derived metadata current", "FAIL" if bad else "PASS",
         "; ".join(bad) if bad else "inventory/matrix/environment/"
         "external-manifest/paper_outputs all verify")


def g13_count_consistency():
    """No hand-maintained artefact counts: the checksum manifest, the
    release manifest, and the prose must agree automatically."""
    lines = (CODE / "artefacts" / "checksums.sha256"
             ).read_text().splitlines()
    man = json.loads((CODE / "artefacts" /
                      "release_manifest.json").read_text())
    problems = []
    if len(lines) != man.get("artefact_files"):
        problems.append(f"checksums.sha256 has {len(lines)} lines but "
                        f"release_manifest says {man.get('artefact_files')}")
    hard = re.compile(r"\b\d{1,2},\d{3}\s+(checksummed\s+)?files\b")
    for doc in ("README.md", "RELEASE_CHECKLIST.md", "docs/REPRODUCIBILITY.md"):
        p = CODE / doc
        if p.exists():
            for m in hard.finditer(p.read_text()):
                problems.append(f"{doc} hardcodes a file count: "
                                f"{m.group(0)!r}")
    gate("G13 manifest count consistency", "FAIL" if problems else "PASS",
         "; ".join(problems[:3]) if problems
         else f"manifest and checksum counts agree ({len(lines)} files); "
              "no hardcoded counts in prose")


def run_profile(name, cmd, timeout):
    r = subprocess.run(cmd, cwd=CODE, timeout=timeout,
                       capture_output=True, text=True)
    if r.returncode < 0:
        # Signal-killed (native warm-up SIGSEGV); a genuine suite or
        # profile failure exits with a positive code. Retry once.
        r = subprocess.run(cmd, cwd=CODE, timeout=timeout,
                           capture_output=True, text=True)
    tail = (r.stdout + r.stderr).strip().splitlines()
    gate(name, "PASS" if r.returncode == 0 else "FAIL",
         tail[-1][:150] if tail else "")


def main():
    skip = "--skip-profiles" in sys.argv
    g1_syntax()
    g2_imports()
    g3_config_syntax()
    g4_hygiene()
    g5_sizes()
    g6_mandatory()
    g7_readme_links()
    g11_legal()
    g13_count_consistency()
    if not skip:
        g12_derived_metadata()
        run_profile("G8 invariant tests (causal windows)",
                    [sys.executable, "tests/test_causal_windows.py"], 300)
        run_profile("G8 invariant tests (submission)",
                    [sys.executable, "tests/test_submission_invariants.py"],
                    300)
        run_profile("G8 invariant tests (streaming extras)",
                    [sys.executable, "tests/test_streaming_extras.py"], 600)
        run_profile("G9 smoke profile",
                    [sys.executable, "scripts/reproduce_smoke.py"], 600)
        run_profile("G10 artefact verification",
                    [sys.executable, "scripts/verify_artefacts.py"], 1200)
    print()
    fails = [r for r in RESULTS if r[1] == "FAIL"]
    print(f"validate-release: {len(RESULTS) - len(fails)}/{len(RESULTS)} "
          f"gates passed")
    for name, _s, detail in fails:
        print(f"  FAILED {name}: {detail}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
