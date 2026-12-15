"""
Find and import plot definition files without touching ``sys.path``.

Files are first inspected statically (:func:`scan_file`) so that ordinary
scripts lying around in a study directory are never executed. Only files that
import from ``bennch.plot`` and define at least one class are candidates.
"""

import ast
import hashlib
import importlib.util
import inspect
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from bennch.plot.view.definition import PlotDefinition

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FileScan:
    """
    Static information about a Python file.

    Attributes
    ----------
    path:
        The scanned file.
    candidate:
        True if the file may contain plot definitions.
    names:
        String literals assigned to ``name`` in class bodies (lookup hints).
    error:
        Set if the file could not be read or parsed.
    """

    path: Path
    candidate: bool = False
    names: frozenset[str] = field(default_factory=frozenset)
    error: str | None = None


def _imports_bennch_plot(node: ast.AST) -> bool:
    "Return True if ``node`` imports ``bennch.plot`` or one of its submodules."
    if isinstance(node, ast.ImportFrom):
        return node.level == 0 and (node.module or "").split(".")[:2] == ["bennch", "plot"]
    if isinstance(node, ast.Import):
        return any(alias.name.split(".")[:2] == ["bennch", "plot"] for alias in node.names)
    return False


def _class_name_literals(cls: ast.ClassDef) -> set[str]:
    "Return string literals assigned to ``name`` directly in the class body."
    names = set()
    for stmt in cls.body:
        if isinstance(stmt, ast.Assign):
            targets = stmt.targets
        elif isinstance(stmt, ast.AnnAssign):
            targets = [stmt.target]
        else:
            continue
        value = stmt.value
        if (
            any(isinstance(t, ast.Name) and t.id == "name" for t in targets)
            and isinstance(value, ast.Constant)
            and isinstance(value.value, str)
        ):
            names.add(value.value)
    return names


# Fallback for files that cannot be parsed: ``name = "..."`` assignments.
NAME_PATTERN = re.compile(rb"""^\s+name\s*(?::[^=\n]*)?=\s*["']([^"'\n]+)["']""", re.MULTILINE)


def scan_file(path: Path) -> FileScan:
    """
    Check whether ``path`` may define plots, without executing it.

    For files that cannot be parsed, ``names`` holds the names found by a
    textual search, so that lookups can report the broken file.
    """
    try:
        source = path.read_bytes()
    except OSError as exc:
        return FileScan(path, candidate=True, error=f"{type(exc).__name__}: {exc}")
    try:
        tree = ast.parse(source, filename=str(path))
    except (SyntaxError, ValueError) as exc:
        names = frozenset(m.decode(errors="replace") for m in NAME_PATTERN.findall(source))
        return FileScan(path, candidate=True, names=names, error=f"{type(exc).__name__}: {exc}")
    imports = any(_imports_bennch_plot(node) for node in ast.walk(tree))
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    names = frozenset().union(*(_class_name_literals(cls) for cls in classes)) if classes else frozenset()
    return FileScan(path, candidate=imports and bool(classes), names=names)


def module_name(path: Path, layer: str) -> str:
    "Return a unique, valid module name for ``path`` in ``layer``."
    digest = hashlib.sha1(str(path.resolve()).encode(), usedforsecurity=False).hexdigest()[:8]
    stem = re.sub(r"\W", "_", path.stem)
    return f"_bennch_plot_{layer}_{digest}_{stem}"


def import_file(path: Path, layer: str) -> ModuleType:
    """
    Import ``path`` as an isolated module.

    The module is registered in ``sys.modules`` under a unique name (needed by
    dataclasses, pydantic and pickle), the module search path is not changed.
    ``SystemExit`` raised by the file is converted into a ``RuntimeError``.
    """
    name = module_name(path, layer)
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except SystemExit as exc:
        del sys.modules[name]
        raise RuntimeError(f"{path} called exit({exc.code})") from exc
    except BaseException:
        del sys.modules[name]
        raise
    return module


def definitions_in(module: ModuleType) -> list[type[PlotDefinition]]:
    """
    Return the named plot definitions defined (not imported) in ``module``.

    Only classes that set ``name`` themselves count, matching the static scan
    in :func:`scan_file`; subclasses inheriting a name are helpers.
    """
    return [
        obj
        for _, obj in inspect.getmembers(module, inspect.isclass)
        if issubclass(obj, PlotDefinition)
        and obj.__module__ == module.__name__
        and isinstance(vars(obj).get("name"), str)
        and obj.name
    ]
