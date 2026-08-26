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
