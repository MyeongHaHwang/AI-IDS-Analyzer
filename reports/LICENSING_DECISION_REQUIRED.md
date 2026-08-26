# Licensing decision (RESOLVED 2026-08-26)

**Status: RESOLVED — Apache-2.0 authorized by the authors'
institutions on 2026-08-26.** The canonical Apache-2.0 text
(byte-identical to <https://www.apache.org/licenses/LICENSE-2.0.txt>,
SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`)
was added as `LICENSE`, and every metadata surface listed in "Once
authorized" below was made consistent (README.md, KNOWN_LIMITATIONS.md,
RELEASE_CHECKLIST.md, pyproject.toml, CITATION.cff, plus
docs/TECH_TRANSFER.md, reports/TECH_TRANSFER_READINESS.md,
reports/UNRESOLVED_BLOCKERS.md). Gates G6 and G11 pass.

The remainder of this document is preserved as the audit record of the
pre-authorization state.

---

## Audit findings (re-verified during the v2 build)

1. No `LICENSE` or `COPYING` file exists anywhere in the project
   (public release candidate, development tree, or manuscript tree).
2. No document in the project records an authorization to apply
   Apache-2.0 or any other license to the framework source.
3. The internal record documents an institutional intellectual-property
   position (KEPRI) for the framework source; the manuscript's
   author-input checklist explicitly lists IP release approval as a
   pending author/institution action.
4. README, KNOWN_LIMITATIONS.md, RELEASE_CHECKLIST.md, pyproject.toml,
   and CITATION.cff consistently state "not yet licensed"; there is no
   contradictory "licensed" claim anywhere in this repository.

Conclusion: state **(3) — institutional authorization cannot be
confirmed**. Per policy, no license file was created or chosen by
tooling.

## What the authors/institutions must decide

1. Whether KEPRI (and co-author institutions) authorize public release
   of the framework source, and under which license (the paper's
   availability statement asserts public release, so a permissive
   license such as Apache-2.0 or MIT is the natural fit — but this is
   a legal decision, not a technical one).
2. Whether the external artefact archive (predictions, model bundles)
   falls under the same license.

## Once authorized

Add the `LICENSE` file, then make these surfaces consistent (G11
checks them): `README.md` (License section), `KNOWN_LIMITATIONS.md`
(remove blocker 1), `RELEASE_CHECKLIST.md`, `pyproject.toml`
(`license` field), `CITATION.cff` (`license` field). Re-run
`make validate-release`.
