# Versioning and releases

Development uses `YYYY.MM.DD`. The planned version is `2026.12.30`.
Align the distribution, import package, lockfile, citation, CodeMeta record,
summary configuration and first planned changelog heading. Keep
`software.version` in the [fact ledger](../manuscript-facts.json) current.
Run the [hydration checks](../manuscript/README.md#edit-the-manuscript)
and verify the installed wheel as described in the [API guide](../api.md).
The software date does not change record IDs, schema or bundle formats.

The [v0.3.0 release](../releases/v0.3.0.md) is the last published software.
Its [citation](../releases/v0.3.0/CITATION.cff) is preserved from the
`manuscript-v1` tag. The preferred citation and DOI refer to the paper.
The print build binds its source links to the committed revision.

Before a release, run the full test suite, synchronize metadata with the
actual publication date, record release notes under `docs/releases/` and
rebuild both editions. Create a release, tag or DOI only with maintainer
authorization. Never move or delete published tags or DOIs.
