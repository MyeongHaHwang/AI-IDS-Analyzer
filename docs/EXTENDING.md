# Extending the framework

Scaffolding lives in `extensibility/`; each generator writes a
skeleton into the corresponding registry and wires it into the
configuration so the framework picks it up by module name.

## New algorithm

```bash
python3 extensibility/add_algorithm.py --name my_algo
```

Creates `algorithms/my_algo.py` from a template, registers it inside
`iutils/autils.py`, and inserts a disabled-by-default switch in every
top-level dataset YAML. Implement the common interface
(`algorithms/algorithm.py`): `learning(windows)` and
`detection(window)`; hyperparameters, scaler choice, and seed come
from the run YAML (`get_hyperparameters`, `get_scaler_name`,
`get_seed`). Reference implementations: `decision_tree.py`
(classical), `anomaly_transformer.py` (the paper's extension case
study — a research model with its own training loop integrated through
the same interface).

## New feature

```bash
python3 extensibility/add_feature.py --type flow --name my_feature
# --type packet for packet-level features
```

Writes `features/<type>/my_feature.py`, appends the feature to every
dataset YAML under `feature_extractor.features.<type>`, and prints
guidance for re-running `renew.py` so `iutils/futils.py` picks the
file up automatically. After adding, regenerate the inventory
(`python3 scripts/build_component_inventory.py`) — the paper's
"44 flow features" statement describes the published study, not a cap.

## New metric

```bash
python3 extensibility/add_metric.py --name my_metric
```

Creates `metrics/my_metric.py` against the base in `metrics/metric.py`
and enables it in the dataset YAMLs.

## New dataset

```bash
python3 extensibility/add_dataset.py --name my_dataset
```

Creates a `my_dataset.yaml` skeleton. Then provide either raw captures
plus a per-packet label file, or a flow-record CSV matching the flow
schema (see `docs/DATASETS.md` and `data/README.md`), add acquisition/
preparation entries (`scripts/download_data.py`,
`scripts/prepare_dataset.py`), and record prepared-split checksums in
`data/dataset_checksums.json`.

## Extension acceptance test

`AT-10` in `reports/TECH_TRANSFER_READINESS.md`: run the matching
`extensibility/add_*.py` generator in a scratch copy, confirm the
framework loads the new module by name, then discard the copy. This
validates the plug-in path without polluting the registries.
