# Troubleshooting

**`make smoke` fails at affinity / few cores.** Core pinning
(`os.sched_setaffinity` to cores 2 and 4) is wrapped in `try/except`
and degrades gracefully on small machines; if a cell still behaves
oddly on < 4 physical cores, expect noisier latency numbers, not
failures. The accounting identities must hold regardless.

**`import tensorflow` / `import torch` errors.** Only the
deep-learning algorithms need them. The verification profiles
(`make test`, `make smoke`, `make verify-artefacts`) run without
either. Install the extras from `requirements.lock.txt` when running
CNN/RNN/LSTM/FFNN (TensorFlow/Keras) or the Anomaly Transformer
(PyTorch).

**`download_data.py` exits with code 2.** That is the documented
"manual action required" state — the printed instructions name the
provider page and target paths. Kaggle-based helpers need Kaggle
credentials configured for `kagglehub`.

**Checksum mismatch on a dataset file.** You have a different version
of the corpus than the recorded one. The script refuses to continue —
delete the file and re-acquire from the named source. Do not edit
`data/dataset_checksums.json` to make it pass.

**`verify-artefacts` fails after local edits.** The recorded
artefacts under `results/` are outputs of record; any byte change
fails the registry gate. Restore from your clone. Regeneration
outputs belong under `outputs/`.

**Framework run crashes on huge CSVs.** The historical full-corpus
loads (CIC-IDS-2018, CICIoT2023 unsampled) need tens of GB of RAM;
use the documented bucket-capped preparation
(`scripts/prepare_dataset.py`), which is what the paper runs used.

**LaTeX tables look different.** Table `.tex` files are byte-stable
given identical artefacts; a diff means your artefacts differ (check
`scripts/verify_artefacts.py` output). Figure PDFs embed timestamps
and are never byte-stable — that is expected.

**Sporadic SIGSEGV (rc 139 / -11, empty stderr) during imports or
validation profiles.** Observed on the reference host as a rare,
non-deterministic native/interpreter warm-up crash on process start;
it is unrelated to the repository code. `validate_release.py` and
`verify_artefacts.py` retry signal-killed subprocesses (a genuine
failure always exits with a positive code and a traceback). If crashes
persist at a high rate on your machine, suspect the host (memory
pressure, hardware) rather than the framework.

**`joblib.load` warning about pickles.** Model bundles are pickles:
load only bundles you trained yourself or whose SHA-256 you verified
(see SECURITY.md).
