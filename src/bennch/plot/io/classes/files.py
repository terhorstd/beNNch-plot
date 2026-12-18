"""
Find and import plot definition files without touching ``sys.path``.

Files are first inspected statically (:func:`scan_file`) so that ordinary
scripts lying around in a study directory are never executed. Only files that
import from ``bennch.plot`` and define at least one class are candidates.
"""

import ast
import hashlib
import importlib.metadata
import importlib.util
import inspect
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from bennch.plot.view.definition import PlotDefinition, command_name_of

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
        Command line names of the non-abstract top-level classes (lookup
        hints; whether a class is a plot is only known after importing).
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


def _is_abstract(cls: ast.ClassDef) -> bool:
    "Return True if the class statement says ``abstract=True``."
    return any(
        kw.arg == "abstract" and isinstance(kw.value, ast.Constant) and kw.value.value is True for kw in cls.keywords
    )


#: Fallback for files that cannot be parsed: top-level class statements.
CLASS_PATTERN = re.compile(rb"^class\s+(\w+)", re.MULTILINE)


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
        names = frozenset(command_name_of(m.decode(errors="replace")) for m in CLASS_PATTERN.findall(source))
        return FileScan(path, candidate=True, names=names, error=f"{type(exc).__name__}: {exc}")
    imports = any(_imports_bennch_plot(node) for node in ast.walk(tree))
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    names = frozenset(command_name_of(cls.name) for cls in classes if not _is_abstract(cls))
    return FileScan(path, candidate=imports and bool(classes), names=names)


def module_name(path: Path) -> str:
    "Return a unique, valid module name for the file ``path``."
    digest = hashlib.sha1(str(path.resolve()).encode(), usedforsecurity=False).hexdigest()[:8]
    stem = re.sub(r"\W", "_", path.stem)
    return f"_bennch_plot_{digest}_{stem}"


#: Module attribute set by :func:`import_file`: the reference of the file, its
#: source path as configured plus file name (e.g. ``myplots/mine.py``), so that
#: references do not depend on the working directory.
ORIGIN_ATTRIBUTE = "__bennch_plot_origin__"


def import_file(path: Path, reference: str) -> ModuleType:
    """
    Import ``path`` as an isolated module, recording ``reference`` in it.

    The module is registered in ``sys.modules`` under a unique name (needed by
    dataclasses, pydantic and pickle), the module search path is not changed.
    ``SystemExit`` raised by the file is converted into a ``RuntimeError``.
    """
    name = module_name(path)
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    setattr(module, ORIGIN_ATTRIBUTE, reference)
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

    Abstract classes (``abstract=True`` in the class statement) are skipped,
    matching the static scan in :func:`scan_file`.
    """
    return [
        obj
        for _, obj in inspect.getmembers(module, inspect.isclass)
        if issubclass(obj, PlotDefinition) and obj.__module__ == module.__name__ and not obj.abstract
    ]


def definition_ref(cls: type) -> str:
    """
    Return the reference of a plot class for the plot metadata.

    ``<module>.<class>`` for installed modules, ``<file reference>:<class>``
    for files loaded by :func:`import_file` (their module names are
    synthetic), e.g. ``myplots/mine.py:ThreadScalingPlot``. The file content
    is covered by :func:`source_digest`.
    """
    origin = getattr(sys.modules.get(cls.__module__), ORIGIN_ATTRIBUTE, None)
    return f"{origin}:{cls.__qualname__}" if origin else f"{cls.__module__}.{cls.__qualname__}"


def distribution_of(cls: type) -> str | None:
    """
    Return ``<name>==<version>`` of the distribution defining ``cls``.

    None for classes from plot files (:func:`import_file`) and from modules
    that belong to no installed distribution. The distribution is the
    longest dash-joined prefix of the module name that is installed
    (``bennch.plot.builtins.scaling`` → ``bennch-plot``), else the one
    providing the top-level package.
    """
    module = sys.modules.get(cls.__module__)
    if module is None or hasattr(module, ORIGIN_ATTRIBUTE):
        return None
    parts = cls.__module__.split(".")
    candidates = ["-".join(parts[:i]) for i in range(len(parts), 0, -1)]
    candidates += importlib.metadata.packages_distributions().get(parts[0], [])
    for name in candidates:
        try:
            distribution = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            continue
        return f"{distribution.metadata['Name']}=={distribution.version}"
    return None


def source_digest(cls: type) -> str:
    """
    Return a hash of the source files defining ``cls`` and its bases.

    Covers the modules of all classes in the MRO except
    :class:`PlotDefinition` and its own bases, so edits of the class, its
    bases and module-level helpers next to them change the digest. Modules
    without a source file are skipped; unreadable files enter by name only.
    """
    excluded = set(PlotDefinition.__mro__)
    files = dict.fromkeys(
        getattr(sys.modules.get(base.__module__), "__file__", None) for base in cls.__mro__ if base not in excluded
    )
    digest = hashlib.sha256()
    for file in files:
        if file:
            try:
                digest.update(Path(file).read_bytes())
            except OSError as exc:
                log.warning("cannot read %s for the plot source digest: %s", file, exc)
                digest.update(f"unreadable:{file}".encode())
    return digest.hexdigest()
