# AI-IDS-Analyzer — one-command interface.
# All targets return non-zero on failure and write only under outputs/
# (published artefacts under results/ are never overwritten by default).

PY ?= python3

.PHONY: help setup test smoke verify-artefacts reproduce-paper \
        validate-release clean coverage inventory

help:
	@echo "Targets:"
	@echo "  setup             install the pinned Python environment"
	@echo "  test              run the invariant test suites"
	@echo "  smoke             synthetic end-to-end smoke profile (<1 min)"
	@echo "  verify-artefacts  regenerate all published tables/figures from"
	@echo "                    recorded artefacts and compare (minutes)"
	@echo "  reproduce-paper   full experimental reproduction (needs the"
	@echo "                    datasets; see docs/REPRODUCIBILITY.md)"
	@echo "  validate-release  every machine-checkable release gate"
	@echo "  clean             remove generated outputs/"
	@echo "  coverage          line coverage of the core streaming modules"
	@echo "  inventory         regenerate derived metadata (component"
	@echo "                    inventory, claim-evidence matrix, environment"
	@echo "                    records, paper_outputs, SBOM)"

setup:
	$(PY) -m pip install -r requirements.txt
	@echo "For the exact environment of record use:"
	@echo "  $(PY) -m pip install -r requirements.lock.txt"

test:
	$(PY) tests/test_causal_windows.py
	$(PY) tests/test_submission_invariants.py
	$(PY) tests/test_streaming_extras.py

coverage:
	$(PY) -m coverage erase
	-COVERAGE_CORE=sysmon $(PY) -m coverage run tests/test_causal_windows.py
	-COVERAGE_CORE=sysmon $(PY) -m coverage run tests/test_streaming_extras.py
	-COVERAGE_CORE=sysmon $(PY) -m coverage run scripts/reproduce_smoke.py
	$(PY) -m coverage combine
	$(PY) -m coverage report

inventory:
	$(PY) scripts/build_component_inventory.py
	$(PY) scripts/build_claim_evidence_matrix.py
	$(PY) scripts/build_environment_records.py
	$(PY) scripts/build_paper_outputs.py
	$(PY) scripts/build_external_artifacts_manifest.py
	$(PY) scripts/build_sbom.py

smoke:
	$(PY) scripts/reproduce_smoke.py

verify-artefacts:
	$(PY) scripts/verify_artefacts.py

reproduce-paper:
	$(PY) scripts/reproduce_paper.py --dry-run
	@echo ""
	@echo "The plan above is a dry run. Execute for real with:"
	@echo "  $(PY) scripts/reproduce_paper.py --allow-overwrite"

validate-release:
	$(PY) scripts/validate_release.py

clean:
	rm -rf outputs/*
	rm -f .coverage .coverage.*
	@touch outputs/.gitkeep
