# data/ — acquisition tooling and checksums (no data payloads)

This directory intentionally contains **no raw third-party dataset
payloads** — their licenses do not uniformly permit redistribution.
It ships:

- `dataset_checksums.json` — SHA-256 of every prepared split used in
  the paper (the preparation is deterministic; a mismatch means your
  raw input or code differs from the record).
- `raw_input_checksums.json` — SHA-256 of the raw provider files where
  stable, so a silently different dataset version is detected before
  preparation.
- Per-dataset acquisition/preparation helpers:
  `cicids2017/`, `cicids2018/`, `ciciot2023/`, `ton-iot/`
  (`download.py`: acquire where automatable, normalise headers/labels,
  write prepared splits) and `unsw-mg24/` (`prepare.py`: CICFlowMeter
  v4 column mapping, capture-grouped file-disjoint splits).

## Workflow

```bash
python3 scripts/download_data.py --list          # acquisition status
python3 scripts/download_data.py <dataset>       # acquire (or print
                                                 # manual steps; exit 2)
python3 scripts/prepare_dataset.py <dataset>     # prepare + verify
```

Datasets whose providers require manual/authenticated access
(e.g., UNSW-MG24 via IEEE DataPort) print the exact next action and
exit with code 2 — this is expected, not an error in the tooling.

Full per-dataset details (providers, URLs, versions, split policies,
sample counts, duplication/label caveats): `../docs/DATASETS.md`.
