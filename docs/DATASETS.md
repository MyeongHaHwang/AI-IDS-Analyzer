# Datasets

Eight public NIDS corpora are evaluated. **No raw third-party payload
is redistributed here** — licenses do not uniformly permit it. For
each corpus this page records the provider, acquisition route,
expected files, checksum policy, split policy, and audited caveats.
The machine-readable manifests are:

- `data/dataset_checksums.json` — SHA-256 of every prepared split used
  in the paper (16 files);
- `data/raw_input_checksums.json` — SHA-256 of the raw Mirai capture
  files consumed by the PCAP experiments;
- supplement table S11 (split audit) and
  `results/cn_revision/processed/mg24_provenance.json` — audited
  duplication/label findings.

Acquisition: `python3 scripts/download_data.py <dataset>` (verifies
checksums; refuses unexpected versions; prints exact manual steps when
automated download is impossible; idempotent).

| Dataset | Provider | Acquisition | Expected prepared files | Split policy |
|---|---|---|---|---|
| Mirai (Kitsune) | Mirsky et al., NDSS'18 | manual (Kitsune distribution; raw-file SHA-256 pinned) | `data/mirai/{training,test}.pcap`, `.label`, `{training,test}-flow.csv` | temporal within-trace split (recorded) |
| NSL-KDD | CIC / University of New Brunswick — https://www.unb.ca/cic/datasets/nsl.html | manual download, then framework schema conversion | `data/nsl-kdd/{training,test}-flow.csv` | official KDDTrain+/KDDTest+ |
| UNSW-NB15 | UNSW Canberra — https://research.unsw.edu.au/projects/unsw-nb15-dataset | manual | `data/unsw-nb15/{training,test}-flow.csv` | official partitions |
| UNSW-MG24 | IEEE DataPort (doi:10.1109/OJCS.2025.3564266) | manual, authenticated; then `python3 data/unsw-mg24/prepare.py` | `data/unsw-mg24/{training,test}-flow.csv` | capture-grouped, file-disjoint (this work) |
| ToN-IoT | UNSW Canberra — https://research.unsw.edu.au/projects/toniot-datasets | automated helper (`data/ton-iot/download.py`, kagglehub `dhoogla/nftoniot`) | `data/ton-iot/{training,test}-flow.csv` | local row split, seeded |
| CIC-IDS-2017 | CIC/UNB — https://www.unb.ca/cic/datasets/ids-2017.html | automated helper (kagglehub `chethuhn/network-intrusion-dataset`) | `runs/cicids2017-{train,test}.csv` | row split over merged days, seeded, bucket-capped |
| CSE-CIC-IDS2018 | CIC/UNB — https://www.unb.ca/cic/datasets/ids-2018.html | automated helper (kagglehub `solarmainframe/ids-intrusion-csv`) | `runs/cicids2018-{train,test}.csv` | row split over merged days, seeded, bucket-capped |
| CICIoT2023 | CIC/UNB — https://www.unb.ca/cic/datasets/iotdataset-2023.html | automated helper (kagglehub `akashdogra/cic-iot-2023`) | `runs/ciciot2023-{train,test}.csv` | row split, seeded, bucket-capped |

Kaggle-based helpers need Kaggle credentials; the official provider
pages above are the canonical sources — the helpers verify that what
was fetched matches the recorded checksums, so a differing mirror
version cannot silently enter the pipeline.

## Test-partition sizes and audited caveats (from the published split audit)

| Dataset | Test rows | Audited caveat |
|---|---|---|
| Mirai | 9,335 | test ⊂ train time-range; 91.8% cross-duplication (memorisation risk) |
| NSL-KDD | 22,544 | official split; 17 test-only classes |
| UNSW-NB15 | 82,332 | official split; 26.4% cross-duplication |
| UNSW-MG24 | 8,260 | capture-grouped, file-disjoint, but 79.9% of test windows have a 2-decimal feature duplicate in training; capture-level labels |
| ToN-IoT | 24,418 | local row split; 51.3% cross-duplication |
| CIC-IDS-2017 | 23,741 | row split over merged days; 26.3% cross-dup; known label defect |
| CSE-CIC-IDS2018 | 33,817 | row split over merged days; 33.2% cross-dup; bucket-capped |
| CICIoT2023 | 89,073 | row split; 0.0% cross-dup; bucket-capped |

Consequence (stated in the paper): detection scores on heavily
duplicated corpora support within-benchmark relative comparison, not
independent deployment generalisation.

## Preparation

- CIC corpora / ToN-IoT: `data/<ds>/download.py` normalises headers
  and labels; `scripts/prepare_dataset.py` converts to the framework
  flow schema, subsamples (documented bucket caps), and writes the
  paper run config. Deterministic given raw data + config + seed.
- UNSW-MG24: `data/unsw-mg24/prepare.py` maps CICFlowMeter v4 columns
  to framework features, labels by capture filename (13 attack
  families + kill-chain step), and produces capture-grouped splits
  from disjoint capture lists.
- Mirai: flow CSVs are produced by the causal window pipeline
  (`src/streaming/pipeline.py`) from the pinned raw capture.
- Every produced file is checked against
  `data/dataset_checksums.json`.

## Redistribution status

All eight corpora are publicly available from their providers and
remain subject to the providers' licenses/terms. This repository ships
acquisition tooling, preparation code, and checksums — not the data.
