# FINAL AUDIT REPORT — Computer Networks submission

| # Check | Status | Evidence | Source | Action |
|---|---|---|---|---|
| 1 abstract ≤250 words | PASS | 243 words (canonical count) | 0-abstract.tex | rewritten |
| 2 keywords 1-7 | PASS | 6 keywords | main.tex | - |
| 3 highlights 3-5 | PASS | 5 bullets | main.tex | rewritten |
| 4 highlights ≤85 chars | PASS | max 69 | main.tex | rewritten |
| 5 no revision-history language | PASS | second-pass sweep found 7 residuals (t_capacity caption "earlier revision's non-monotonic cells"; §1 "earlier per-stage diagnostics"; §2 "our own earlier results"; §5 "The earlier observation"; Fig.3 caption "replaces the earlier version"; §8 "our own earlier evaluation rounds"); all neutralised, generator script caption string corrected; grep now clean incl. bare "earlier" | sections_comnet/, tables_generated/, generate_cn_rev_tables.py | fixed 2026-08-15 verification pass |
| 6 no 'Analyzer ,' defect | PASS | grep clean | - | - |
| 7 no unsupported 'fully repaired' | PASS | grep clean | - | qualified with CI |
| 8 no 'true sustainable rate' | PASS | grep clean | - | bounded wording |
| 9 window-replay tables not 'end-to-end' | PASS | orphan legacy table not referenced by manuscript; all referenced replay tables mode-labelled | tables_generated/ | check restricted to referenced tables |
| 10 Mirai counts reconcile | PASS | 9,335=9,331+4 in both captions | t_causal_ablation/t_detection_quality | accounting added |
| 11 T4/T12 difference explained | PASS | both captions declare distinct fitted artefacts + populations | captions | explained, not merged |
| 12 Figure 3 bundles traceable | PASS | mirai points = C-C bundle (identical to latency cells); MG24 contrast disclosed in caption | generate_cn_rev_tables.py | rebundled |
| 13 queue accounting closes | PASS | validate_cn_rev 10/10 | VALIDATION_REPORT.md | - |
| 14 terminal batch classified correctly | PASS | terminal partial batch (10 ev) completed 21ms post-end → drain; summary==event recount | ci_recomputation/tb_verify.* | caption+methods state rule |
| 15 numerical claims map to artefacts | PASS | derive_cn_rev_claims all PASS | headline_claims.json | - |
| 16 no main table after References | PASS | refs pp.28-31 of submission build; last table p.24 | main_submission_build.pdf | Table 12 → Supplementary S1 |
| 17 supplementary references resolve | PASS | S1 present in supplement | supplementary.tex | - |
| 18 no undefined refs/citations | PASS | tectonic build: 0 errors; log grep undefined=0 | main.log | - |
| 19 no visible hyperlink borders | PASS | hyperref[hidelinks] | pkgs.tex | fixed earlier |
| 20 no placeholders/fake DOIs | PASS | [] | - | - |

**20 checks: 20 PASS, 0 FAIL**

## Independent verification pass (2026-08-15, second session)

All 20 checks were re-verified rather than trusted. Additional defects
found and fixed:

1. **Residual revision-history language** (check 5, 7 instances) — see
   amended evidence above. §9 wording defect also caught: §5 still said
   "the six models statistically indistinguishable"; replaced with "no
   statistically detectable difference … under the low-powered
   time-block bootstrap", with an explicit note that overlap is not
   evidence of equivalence.
2. **Figure 3 caption** did not carry the artefact-identity disclosure
   the changelog claimed; caption now states Mirai points are
   artefact-identical (C-C bundle) and MG24 points pair the canonical
   offline run's quality with the measured serving cost (distinct
   fitted artefacts), matching fig_pareto_v2's actual data sources.
3. **Silent glyph loss**: raw U+2014 em-dashes in generated captions
   (t_causal_ablation, t_openloop_workload, s_multiseed) and a U+FFFD
   replacement character in §4.2's CIC-IDS-2017 mojibake-label
   description were unrepresentable in the fonts and vanished from the
   PDF. Replaced with `---` / descriptive prose; generator script
   strings corrected. Rebuild now reports zero missing-character
   warnings.
4. **"released" overstatements** (§15): "released metric
   implementations / released scripts / released validation
   components" reworded to "included in the artefact package"
   (availability.tex, 4-methodology.tex, 7-discussion.tex).
5. **Artefact package refresh**: the packaged copy of
   generate_cn_rev_tables.py, its MANIFEST.csv row, CHECKSUMS.sha256
   entry, and artifact_package.zip were regenerated to match the
   corrected source; submission PDFs re-copied from the clean rebuild
   (main 31 pp, supplementary 21 pp; 0 errors, 0 undefined refs,
   0 missing characters).

Abstract count cross-check: 220 words by this pass's counter
(LaTeX-stripped, whitespace-split), 243 by the prior counter — both
comfortably ≤250.

## Blocked items (author action required, not evidence defects)
- Corresponding-author designation and e-mail: absent in the project (never present in the original submission files); must be added by the authors before upload. [BLOCKED]
- Declarations (AI use, competing interests): truthful drafts inserted in main.tex, flagged 'AUTHOR ACTION REQUIRED'.
- Repository DOI: none exists; availability statement says 'provided as supplementary material accompanying this submission' (no DOI invented).
