#!/usr/bin/env bash
# Run the project's checks, as in CI. Usage: tools/check.sh [lint|test|all]
#
#   lint  tool versions in sync (tools/check_versions.py), formatting (black,
#         isort), style (flake8, pydocstyle), types (mypy) and pylint
#   test  pytest including doctests of the package
#
# Requires the "check" extra: pip install -e ".[check]"
set -euo pipefail
cd "$(dirname "$0")/.."

# Run one named check; on GitHub Actions its output is a collapsible group.
run() {
    local name=$1; shift
    if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::group::$name"; else echo "--- $name"; fi
    "$@"
    if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::endgroup::"; fi
}

lint() {
    run versions python tools/check_versions.py
    run black black --check --diff src tests tools
    run isort isort --check-only --diff src tests tools
    run flake8 flake8 src tests tools
    run pydocstyle pydocstyle src tests tools
    # mypy resolves the bennch namespace package from src/ (see [tool.mypy])
    run mypy bash -c "cd src && mypy -p bennch.plot"
    run pylint pylint src/bennch/plot
}

tests() {
    # The addopts in pyproject.toml need pytest plugins (pytest-black, ...)
    # that duplicate the lint step; they are disabled here.
    run pytest pytest -o addopts="" -o required_plugins="" --doctest-modules src/bennch/plot/models tests
}

case "${1:-all}" in
    lint) lint ;;
    test) tests ;;
    all) lint; tests ;;
    *) echo "usage: $0 [lint|test|all]" >&2; exit 2 ;;
esac
