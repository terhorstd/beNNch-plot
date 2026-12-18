#!/usr/bin/env python
"""
Check that pre-commit uses the tool versions pinned in pyproject.toml.

The "check" extra in pyproject.toml is the authoritative list of tool
versions (see docs/developer/maintenance.md). This script reports hook
revisions and additional_dependencies that differ from it, and tools that
are not pinned with ``==`` in either file. Exit code 1 on any mismatch.
"""

import re
import sys
import tomllib
from pathlib import Path

from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parent.parent
# pre-commit hook repositories whose rev is the version of a pinned package
HOOK_PACKAGES = {
    "https://github.com/psf/black": "black",
    "https://github.com/PyCQA/isort": "isort",
    "https://github.com/PyCQA/flake8": "flake8",
    "https://github.com/PyCQA/pydocstyle": "pydocstyle",
    "https://github.com/pre-commit/mirrors-mypy": "mypy",
    "https://github.com/PyCQA/pylint": "pylint",
}
REQUIREMENT = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*(==|>=|<|<=|>|~=)?\s*([^\s;]*)")


def normalize(name: str) -> str:
    "Return the normalized package name (PEP 503)."
    return re.sub(r"[-_.]+", "-", name).lower()


def check_pins() -> dict[str, str | None]:
    "Return {package: pinned version or None} of the check extra."
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    pins: dict[str, str | None] = {}
    for requirement in project["optional-dependencies"]["check"]:
        match = REQUIREMENT.match(requirement)
        assert match, requirement
        name, operator, version = match.groups()
        pins[normalize(name)] = version if operator == "==" else None
    return pins


def main() -> int:
    "Compare both files and print the differences."
    pins = check_pins()
    config = YAML(typ="safe").load((ROOT / ".pre-commit-config.yaml").read_text())
    problems = []
    for repo in config["repos"]:
        package = HOOK_PACKAGES.get(repo["repo"])
        if package is not None:
            rev = str(repo["rev"]).removeprefix("v")
            if pins.get(package) != rev:
                problems.append(f"{package}: pre-commit rev {rev}, pyproject {pins.get(package)}")
        for hook in repo.get("hooks", []):
            for requirement in hook.get("additional_dependencies", []):
                name, operator, version = REQUIREMENT.match(requirement).groups()  # type: ignore[union-attr]
                name = normalize(name)
                if pins.get(name) is None:
                    continue  # runtime library or intentionally unpinned (pytest)
                if operator != "==" or pins[name] != version:
                    problems.append(f"{name}: pre-commit {requirement!r} ({hook['id']}), pyproject =={pins[name]}")
    unpinned = sorted(name for name, version in pins.items() if version is None and name != "pytest")
    problems += [f"{name}: not pinned with == in the check extra" for name in unpinned]
    for problem in dict.fromkeys(problems):
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
