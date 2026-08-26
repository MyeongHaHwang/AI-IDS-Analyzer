# Dataset Split & Leakage Audit (Phase B)

Date: 2026-08-13. Machine-readable companion: `reports/split_leakage_findings.json`.

**Scope.** The eight train/test pairs the models actually consumed:
`data/{mirai,nsl-kdd,unsw-nb15,unsw-mg24}/{training,test}-flow.csv` (per the `*-paper.yaml` configs) and
`runs/{cicids2017,cicids2018,ciciot2023,ton-iot}-{train,test}.csv` (subsampled by `scripts/prepare_dataset.py`).

**Method.** Duplicate detection hashes all feature columns, excluding label/meta columns
(`attack_name`, `attack_flag`, `attack_step`, `window_start`, `window_end`, `src_ip_addr`, `src_port`,
`dst_ip_addr`, `dst_port`, `protocol`, and the NSL-KDD difficulty column). Numeric columns are coerced
jointly across partitions so dtype quirks cannot mask matches. "Exact" = identical feature vector;
"near" = identical after rounding numerics to 4 significant digits. Cross-partition % = share of **test**
rows whose feature vector also occurs in training. Class priors for the full sources were counted by
streaming (`awk`) — the 27 GB CIC-IoT-2023 raw shards were not loaded.

## Summary table

| Dataset | Official split? | Grouping respected? | Zero-shot classes (test-only) | Cross exact-dup % | Cross near-dup % | Bucket distortion (TV dist., train priors) |
|---|---|---|---|---|---|---|
| mirai | No — bundled pcap pair, **test window nested inside train window** | No (same capture, overlapping time) | 0 | **91.83** | 91.83 | n/a (full data used) |
| nsl-kdd | **Yes** (KDDTrain+ 125,973 / KDDTest+ 22,544) | n/a (no session metadata exists) | 17 (by design) | 2.95 | 2.95 | n/a |
| unsw-nb15 | **Yes** (official 175,341 / 82,332 sets) | No metadata in official CSVs | 0 | **26.44** | 26.57 | n/a |
| unsw-mg24 | No — local random 70/30 (seed 42) | No (per-pcap identity discarded) | 0 | 23.37 | 26.23 | n/a (cap 5000 applied at source) |
| ton-iot | No — unseeded per-row random 70/30 | No metadata exists | 0 | **51.29** | 52.65 | 0.385 |
| cicids2017 | No — unseeded per-row random 70/30 across all 8 days | No (days merged before split) | 3 (label defect, not real) | 26.28 | 33.01 | **0.703** |
| cicids2018 | No — unseeded per-row random 70/30 across all 10 days | No (timestamp exists but dropped) | 0 | 33.17 | 39.51 | **0.744** |
| ciciot2023 | No — unseeded per-row random 70/30 over 169 shards | No metadata exists | 1 (garbage row) | 0.00 | 2.67 | 0.569 |

TV dist. = total-variation distance between full-source and subsampled training class priors (0 = identical, 1 = disjoint).

---

## 1. Mirai (`data/mirai/`)

**Provenance.** Bundled `training.pcap` / `test.pcap` converted to 1-second flow windows. The two files are
**not disjoint time segments**: `window_start` spans 1558342580.35–1558342610.25 in training (~30 s) and
1558342590.93–1558342600.83 in test (~9.9 s) — the test interval lies **entirely inside** the training
interval (overlap = 9.9 s = 100 % of the test span). Same capture, overlapping segments.

**Classes.** Train (40,893): benign 38,586; port scanning 1,617; udp flooding 581; bruteforce 109.
Test (9,335): benign 8,583; port scanning 324; udp flooding 225; bruteforce 199 (test has *more*
bruteforce rows than train). No zero-shot classes.

**Duplicates.** Within-train 95.87 %, within-test 93.66 % (windows are highly repetitive), and
**8,572 / 9,335 = 91.83 % of test rows are exact feature-duplicates of training rows** (near-dup identical).
Mirai scores therefore predominantly measure memorization, not generalization.
(Also: 4 unparseable numeric tokens, e.g. `0.0l0`, in `flow_iat_min`-area columns of test-flow.csv.)

## 2. NSL-KDD (`data/nsl-kdd/`)

**Provenance.** Official KDDTrain+ / KDDTest+ partition, bundled verbatim (row counts 125,973 / 22,544
match the official release exactly; the extra unnamed column is the official difficulty score, excluded
from hashing). No local re-splitting.

**Classes.** 23 train / 38 test classes. **17 test-only (zero-shot) classes by design** (apache2,
httptunnel, mailbomb, mscan, named, processtable, ps, saint, sendmail, snmpgetattack, snmpguess,
sqlattack, udpstorm, worm, xlock, xsnoop, xterm — 3,749 rows ≈ 16.6 % of test). Train-only: spy (2),
warezclient (890). Min-support train classes (≤ 50): guess_passwd 53*, buffer_overflow 30, warezmaster 20,
land 18, imap 11, rootkit 10, loadmodule 9, ftp_write 8, multihop 7, phf 4, perl 3, spy 2.

**Duplicates.** Within-train 0.01 %, within-test 0.25 %, cross-partition 2.95 % exact (= near) — a known
property of the official split; acceptable, but should be stated.

## 3. UNSW-NB15 (`data/unsw-nb15/`)

**Provenance.** Official `UNSW_NB15_training-set` / `testing-set` partition (175,341 / 82,332 rows match
exactly; `extratrees` disabled on it via `scripts/patch_unsw_nb15.py` for an unrelated segfault). The
official CSVs strip timestamps and IPs, so no grouping can be verified or enforced; the official partition
mixes the two capture days and is not session-grouped.

**Classes.** Same 10 classes in both partitions, no zero-shot. Train: normal 56,000; generic 40,000;
exploits 33,393; fuzzers 18,184; dos 12,264; reconnaissance 10,491; analysis 2,000; backdoor 1,746;
shellcode 1,133; worms 130. Test: normal 37,000; generic 18,871; exploits 11,132; fuzzers 6,062;
dos 4,089; reconnaissance 3,496; analysis 677; backdoor 583; shellcode 378; worms 44.

**Duplicates.** Within-train 47.84 %, within-test 41.66 %. **Cross-partition exact 26.44 %**
(near 26.57 %): 21,769 test rows recur verbatim in training — heaviest in generic (9,185 / 18,871 = 48.7 %),
dos (59.7 %), analysis (50.2 %). This is a defect of the *official* split (widely reported in the
literature) and must be disclosed even though the split itself is standard.

## 4. UNSW-MG24 (`data/unsw-mg24/`)

**Provenance.** Local `data/unsw-mg24/prepare.py`: walks per-attack `*.pcap_Flow.csv` files, labels by
filename, caps 5,000 rows/bucket, `random.shuffle`, then a **positional 70/30 split (seed 42)**. Flows
from the same pcap capture are pooled before splitting, so **every capture contributes to both partitions**;
the source-file identity is discarded. No chronology preserved (`window_start` zeroed).

**Classes.** 13 classes in both partitions, no zero-shot. Train: benign 3,539; ddos 3,518; nmap_scan 3,493;
dos 3,465; sql_injection 1,529; password_brute 1,419; backdoor 1,278; nikto_scan 233; ransomware 203;
shellshock 175; ftp_brute 173; mitm 173; samba_pivot 75. Test proportional (samba_pivot 43 = min support).

**Duplicates.** Within-train 22.52 %, cross-partition exact 23.37 %, **near 26.23 %**. Extreme case:
**ddos — 1,482 / 1,482 test rows (100 %) are exact duplicates of training rows.** DDoS results on this
dataset carry no generalization signal.

## 5. ToN-IoT (consumed: `runs/ton-iot-{train,test}.csv`)

**Provenance.** `data/ton-iot/download.py` converts the NF-ToN-IoT parquet (Kaggle `dhoogla/nftoniot`)
to CSV and splits **per-row with `random.random() < 0.7` and no seed** (non-reproducible). The models
consumed the further subsample from `scripts/prepare_dataset.py` (reservoir cap 3,000/class, seed 42,
shuffled). NF-ToN-IoT carries only 10 coarse NetFlow features and **no IPs, timestamps, or session IDs** —
no grouping metadata exists at any stage.

**Classes.** 10 classes in both partitions, no zero-shot. All capped at 3,000 except mitm (916 train /
372 test) and ransomware (96 train / 46 test).

**Duplicates.** Within-train 45.68 % (10 low-cardinality features ⇒ massive collisions).
**Cross-partition exact 51.29 %** (12,524 / 24,418 test rows; near 52.65 %). Worst classes: backdoor and
dos 2,905 / 3,000 (~97 %) leaked, ransomware 39 / 46 (85 %), benign 59 %.

**Bucket distortion.** Full training priors vs subsample: injection 39.8 % → 12.0 %, benign 17.1 % → 12.0 %,
scanning 1.8 % → 12.0 %, dos 1.5 % → 12.0 %. TV distance 0.385.

## 6. CIC-IDS-2017 (consumed: `runs/cicids2017-{train,test}.csv`)

**Provenance.** `data/cicids2017/download.py` concatenates all 8 day files (Kaggle MachineLearningCVE
CSVs — **no timestamps or IPs present**) and splits **per-row with unseeded `random.random() < 0.7`**:
flows from the same day/attack session land in both partitions and the split is not reproducible.
`prepare_dataset.py` (cap 3,000, seed 42) then subsamples; it zeroes `window_start`/`window_end`, and its
meta lookup misses the `destination port` column, so `dst_port` is 0 in every runs/ row.

**Label vocabulary defect (item 7).** `download.py::label_attack_step()` rewrites `attack_name` to the
canonical short key **only in the training branch** (`tmp[-2] = k`); the test branch appends the step
without renaming. Resulting vocabularies in the consumed CSVs:

- Train (15 names): benign, bot, **brute force (1,042)**, ddos, dos goldeneye, dos hulk, dos slowhttptest,
  dos slowloris, ftp-patator, heartbleed, infiltration, portscan, **sql injection (17)**, ssh-patator, **xss (476)**
- Test (15 names): the 12 shared names **plus the mojibake test-only names**
  `web attack � brute force` (465), `web attack � xss` (176), `web attack � sql injection` (4)
  (U+FFFD replacement char from the dataset's original "Web Attack – Brute Force" en-dash).

Models can only emit the short names they saw in training (`brute force`, `xss`, `sql injection`), so all
**645 web-attack test rows are structurally unmatchable in per-class scoring** — an artificial "zero-shot"
set created by the pipeline, while the corresponding train-only short names never appear in test.

**Classes / min support.** Train min-support: infiltration 28, sql injection 17, heartbleed 8.
Test: infiltration 8, web attack � sql injection 4, heartbleed 3.

**Duplicates.** Cross-partition exact 26.28 % (near 33.01 %). Worst: portscan 2,938 / 3,000 (97.9 %)
of test rows duplicated in training; ssh-patator 48.7 %.

**Bucket distortion.** Full training priors: benign 80.33 %, dos hulk 8.13 %, portscan 5.62 %, ddos 4.51 %.
Subsample: 10.01 % each for all capped classes. **TV distance 0.703** — benign prior compressed 8×;
accuracy/FPR on the subsample are not comparable to deployment priors.

## 7. CIC-IDS-2018 (consumed: `runs/cicids2018-{train,test}.csv`)

**Provenance.** `data/cicids2018/download.py` concatenates all 10 day files, canonicalises labels, converts
the timestamp to epoch, and splits **per-row, unseeded, `random.random() < 0.7`** — same-day flows mixed
across partitions. The epoch timestamp survives in `data/cicids2018/*-flow.csv` (grouping metadata EXISTS)
but `prepare_dataset.py` drops it (not a registered feature), so the consumed runs/ CSVs retain no day
information and the split does not respect it. `dst_port` also zeroed (same lookup miss as 2017).

**Classes.** 15 real classes + garbage labels from malformed source lines: train `1`×2, `0`×1; test `0`×1.
No real zero-shot classes. Min-support: sql injection 64 train / 23 test; xss 160 / 70; brute force 412 / 199.

**Duplicates.** Cross-partition exact **33.17 %** (near 39.51 %). Worst: ftp-patator 2,998 / 3,000 (99.9 %)
and dos slowhttptest 2,992 / 3,000 (99.7 %) of test rows are verbatim training rows; ssh-patator 52 %, bot 49 %.

**Bucket distortion.** Full training priors: benign 82.98 %, ddos hoic 4.25 %, ddos loic-http 3.57 %.
Subsample: 8.61 % per capped class. **TV distance 0.744** (largest of all datasets).

## 8. CIC-IoT-2023 (consumed: `runs/ciciot2023-{train,test}.csv`)

**Provenance.** `download.py` / `_combine_local.py` over 169 part shards (47-column custom schema —
**no timestamps, IPs, or session IDs exist in the release**), per-row unseeded `random.random() < 0.7`
split, then `prepare_dataset.py` (cap 3,000, seed 42) with a semantically lossy feature remap
(e.g. undirected `min`/`max`/`avg`/`std` routed to "forward" packet-length features).

**Classes.** 34 real classes in both partitions, most capped at 3,000; below-cap classes include
xss 2,717 / 1,129, backdoor_malware 2,192 / 1,026, recon-pingsweep 1,622 / 640, uploading_attack 883 / 369,
browserhijacking (test 1,759), commandinjection (test 1,601), sqlinjection (test 1,548).
Garbage labels from corrupted source lines:
train `0`, `244.6`, `ddos-qynonymousip_flood` (1 row each); test `1` (1 row) — the only "zero-shot" entry.

**Duplicates.** Cross-partition exact 0.00 % (2 rows) — the 46 high-precision float features make exact
collisions rare. Near-dup cross-partition 2.67 %. Low duplication does **not** imply temporal independence:
the per-row split still interleaves each attack run across partitions; it merely cannot be measured because
the release carries no time/session metadata.

**Bucket distortion.** Full training priors are DDoS-dominated (ddos-icmp_flood 15.4 %, ddos-udp_flood
11.6 %, …, benign only 2.35 %); the subsample flattens all capped classes to 3.08 %. TV distance 0.569.
Note the subsample *raises* the benign share (2.35 % → 3.08 %) while cutting every flood class ~3–5×.

---

## Recommendations (what the revised paper must disclose)

1. **Split provenance table.** State per dataset whether the official partition was used (NSL-KDD,
   UNSW-NB15) or a local **per-row random split** (all six others), that the local `download.py` splits are
   **unseeded and therefore not exactly reproducible**, and that `prepare_dataset.py` subsampling uses
   seed 42 with a 3,000-row/class reservoir cap.
2. **Mirai must be reframed or dropped for generalization claims.** The test capture window is nested
   inside the training window and 91.8 % of test feature vectors occur verbatim in training. At minimum,
   report a deduplicated-test sensitivity figure; ideally re-split the pcaps into disjoint time segments.
3. **Report deduplicated-test metrics as a sensitivity analysis** for ToN-IoT (51.3 % cross-partition
   duplicates), CIC-IDS-2018 (33.2 %), UNSW-NB15 (26.4 %, official-split property), CIC-IDS-2017 (26.3 %)
   and UNSW-MG24 (23.4 %; ddos class 100 % duplicated). Per-class results for ftp-patator / dos
   slowhttptest (2018), portscan (2017), backdoor / dos (ToN-IoT) and ddos (MG24) are near-fully leaked.
4. **Fix or disclose the CIC-IDS-2017 label defect.** Either canonicalise test labels the same way as
   training (one-line fix in `download.py`'s test branch, then regenerate), or disclose that the three
   web-attack classes (645 test rows) are unlearnable label artifacts and exclude them from per-class
   macro averages. Also purge the handful of garbage labels (`0`, `1`, `244.6`,
   `ddos-qynonymousip_flood`) from CIC-IDS-2018 / CIC-IoT-2023 runs CSVs.
5. **Disclose prior distortion from bucket capping.** Benign priors shrink from 80–83 % to 8.6–10 % on
   CIC-IDS-2017/2018 (TV 0.70/0.74); accuracy, FPR and cost-sensitive claims on the subsampled splits do
   not transfer to deployment-like priors. Report priors of the evaluated splits alongside the originals,
   or reweight metrics to source priors.
6. **Grouped/temporal sensitivity discussion is needed** for: mirai (overlapping captures),
   cicids2017/2018 (day-wise grouping exists upstream — a day-holdout split is feasible for 2018 using the
   preserved epoch timestamps in `data/cicids2018/*-flow.csv` and for 2017 using the per-day source files),
   unsw-mg24 (per-pcap grouping is recoverable from the source directory tree), and ton-iot / ciciot2023 /
   unsw-nb15 (state explicitly that the releases carry **no** session/time metadata, so grouped splits are
   impossible and results should be labeled "random-split, potentially optimistic").
7. **NSL-KDD zero-shot classes are a feature, not a bug** (17 novel test-only attacks, 16.6 % of test);
   per-class tables should mark them so low recall there is interpreted as intended novelty stress, not error.
