# Maintenance

This page explains how the automated checks are set up, which tool versions they use, and how to move those
versions forward over time.

## Where the checks run

The same checks run in three places:

| Place | File | When | What |
| --- | --- | --- | --- |
| GitHub Actions | `.github/workflows/checks.yml` | every push and pull request | lint on one Python version, tests on all supported versions |
| GitHub Actions | `.github/workflows/docs.yml` | pull requests and pushes to `doc-plots` | documentation build |
| GitLab CI | `.gitlab-ci.yml` | every push and merge request | lint, tests and documentation build |
| pre-commit | `.pre-commit-config.yaml` | locally, on `git commit` | formatting, style, types and pylint on the changed files |

Decisions behind this setup:

- **One definition of the checks.**
  The commands live in `tools/check.sh` (`lint`, `test` or `all`); both CI systems only install the package and
  call this script.
  Run it locally the same way: `pip install -e ".[check]"` and `tools/check.sh`.
- **GitHub and GitLab are kept equivalent.**
  The project can be hosted on either; jobs, Python versions and options are the same in both, and the GitLab
  documentation job mirrors `docs.yml`.
  On GitLab, merge request pipelines replace branch pipelines, so a branch with an open merge request is not
  checked twice.
- **The documentation build fails on any Sphinx warning** (`--fail-on-warning --keep-going`).
  `--keep-going` lists all warnings before the job fails.
  Diagrams are rendered with a pinned PlantUML release on the runner, so no diagram source is sent to an external
  server.
  On GitHub the documentation is built for pull requests and pushes to `doc-plots`, not for every branch push.
- **pre-commit gives early, local feedback.**
  It checks more files than CI (also `tests/`, `examples/` and `docs/conf.py` with mypy and pylint), but only the
  files of a commit.
  Its `bump-my-version` hook updates version strings and is skipped when running all hooks by hand:
  `SKIP=bump-my-version pre-commit run --all-files`.
- **pytest runs without the plugins from `[tool.pytest.ini_options]`.**
  The `addopts` there require plugins such as `pytest-black` that repeat the lint step; `tools/check.sh` disables
  them with `-o addopts="" -o required_plugins=""`.

## Version policy

- **The `check` extra in `pyproject.toml` is the authoritative list of tool versions.**
  CI installs exactly these versions; `.pre-commit-config.yaml` must use the same ones.
  `tools/check_versions.py` compares both files and runs as the first step of `tools/check.sh lint`, so a
  difference fails CI.
- **Pin every tool whose result can change between releases with `==`**: formatters (black, isort), linters
  (flake8, pydocstyle, pylint and its plugin pylint-pydantic), the type checker (mypy) and all stub packages
  (`*-stubs`, `types-*`).
  A new release of one of them may reformat code or report new findings; with pins this happens only in a
  deliberate update, never in an unrelated change.
- **Test runners and libraries get lower bounds only** (`pytest>=9`, the runtime dependencies), because they do
  not change check results.
- **Use stable releases only.**
  `pre-commit autoupdate` takes the newest tag, which can be a pre-release (it once proposed isort `10.0.0b3`);
  replace such a revision by the newest stable release.
- **Choose versions that work together**, not only the newest of each tool:
  - every tool must still support the oldest Python version in `requires-python` (currently 3.11);
  - stub packages follow the library they describe: `pandas-stubs 3.1.x` belongs to pandas 3.1;
  - plugins must match their host: pylint-pydantic must support the pinned pylint version;
  - isort uses the `black` profile, so update black and isort together and check that they agree
    (`tools/check.sh lint` runs both).

  If the newest version of one tool does not fit the others yet, stay on the previous version of that tool and
  note the reason as a comment next to the pin.
- **Update all checking tools together, in a commit of its own** (e.g. `chore(deps): update check tools`), and fix
  the new findings in the same commit.

## Update procedure

1. **Find the new versions.**
   - Hook revisions: `pre-commit autoupdate` updates `.pre-commit-config.yaml` and prints what changed; replace
     pre-releases by the newest stable release.
   - Packages without a hook (stubs, pylint-pydantic): `pip index versions <package>`.
2. **Update the authoritative list**: the `check` extra in `pyproject.toml`.
3. **Mirror it in `.pre-commit-config.yaml`**: the `rev` of each hook (mypy and pylint revisions start with `v`)
   and the pinned entries of `additional_dependencies` (one list, shared by the mypy and pylint hooks).
4. **Verify**:

   ```shell
   pip install -e ".[check]"
   python tools/check_versions.py
   tools/check.sh all
   SKIP=bump-my-version pre-commit run --all-files
   ```

   Fix new findings, or go back to the previous version of a tool, see the version policy.
5. **When the supported Python versions change**, update all of these together:
   - `requires-python` and `[tool.black] target-version` in `pyproject.toml`;
   - `args: ["--python-version=..."]` of the mypy hook in `.pre-commit-config.yaml`;
   - the test matrix in `.github/workflows/checks.yml` and `.gitlab-ci.yml`;
   - the Python version of the lint and docs jobs in `checks.yml`, `docs.yml` and `.gitlab-ci.yml`.
6. **CI infrastructure**, independent of the tools:
   - GitHub actions (`actions/checkout`, `actions/setup-python`, ...) in both workflow files;
   - `PLANTUML_VERSION` and `PLANTUML_SHA256` in `docs.yml` and `.gitlab-ci.yml` (the checksum is the `digest`
     of the release asset, see the comment in `docs.yml`).
7. **Update the example table below** and commit.

## Current setup (example)

State of 2026-12-16. GitHub and GitLab install the `check` extra, so their tool versions are identical by
construction.

| Tool | GitHub Actions | GitLab CI | pre-commit |
| --- | --- | --- | --- |
| black | 26.12.0 | 26.12.0 | 26.12.0 |
| isort | 9.0.2 | 9.0.2 | 9.0.2 |
| flake8 | 7.5.0 | 7.5.0 | 7.5.0 |
| pydocstyle | 6.3.0 | 6.3.0 | 6.3.0 |
| mypy | 2.4.1 | 2.4.1 | 2.4.1 |
| pylint | 4.2.0 | 4.2.0 | 4.2.0 |
| pylint-pydantic | 0.4.1 | 0.4.1 | 0.4.1 |
| matplotlib-stubs | 0.3.11 | 0.3.11 | 0.3.11 |
| pandas-stubs | 3.1.2.261202 | 3.1.2.261202 | 3.1.2.261202 |
| types-python-dateutil, types-requests, types-seaborn | pinned in the `check` extra | same | same |
| pytest | ≥ 9 | ≥ 9 | not used |
| pre-commit-hooks | not used | not used | v6.0.0 |
| Python (lint) | 3.14 | 3.14 | local Python; mypy checks against 3.11 |
| Python (tests) | 3.11 – 3.15 | 3.11 – 3.15 | not used |
| Python, Sphinx, PlantUML (docs) | 3.14, newest Sphinx, 1.2026.10 | 3.14, newest Sphinx, 1.2026.10 | not used |
| GitHub actions | checkout v7, setup-python v7, setup-java v6, cache v6, upload-artifact v7 | not used | not used |
