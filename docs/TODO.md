# Documentation TODO

Gaps found while converting the HedgeDoc drafts into these pages. This file is excluded from the Sphinx build
(see `exclude_patterns` in `conf.py`).

## Configuring Python extractors

- Page: `user-guide/extending.md`, section "Writing own extractors".
- The draft breaks off mid-sentence: "For example, a package usable by `import nestextractors` can be used by
  specifying a ..." The `config.yaml` syntax that selects a Python extractor is missing.
- The drafts name a `bennch.extractors` package with default extractors. It does not exist in `src/` yet; only the
  shell-based `parser` extractor is implemented.

## Set files for publications

- Page: `user-guide/sets.md`, note at the end of "Group internal communication".
- The drafts require adding "the corresponding set files" to supplementary materials of publications, but no
  command produces such a file locally. `set export` writes `<setid>/uuidmap.txt` only on the remote datadump;
  `set show --flat` prints the UUID list. Decide and document the recommended way.
