# Contributing

This repository is primarily a research artifact: it documents and
reproduces the results of a submitted article. The recorded artefacts
under `results/` and `reports/` are outputs of record — pull requests
must not modify them (the release validator fails if a registered
checksum changes).

Welcome contributions:

- bug fixes in the framework or streaming layer (please add or extend
  a test under `tests/`);
- new algorithms, metrics, features, or dataset handlers via the
  scaffolds in `extensibility/` (`add_algorithm.py`, `add_metric.py`,
  `add_feature.py`, `add_dataset.py`);
- portability and documentation improvements.

Before opening a pull request run:

```bash
make test
make smoke
python3 scripts/validate_release.py --skip-profiles
```

All three must pass. New experiment results belong in `outputs/` (or
your fork's own directories), never in `results/`.
