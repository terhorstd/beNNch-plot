"""
Load plot definitions by name from an ordered list of sources (ADR 0003).

Lookup order (the first source defining a name wins):

1. the ``views`` of the project file ``bennch.yaml``, or the directories
   ``.`` and ``plots`` (in this order) if it lists none,
2. the ``views`` of the per-user config, or ``$BENNCH_PLOT_VIEWS_PATH``,
3. the package :mod:`bennch.plot.builtins`.

A source is a directory (``path:``) or an installed package (``module:``).
Files of directories are imported only if they import from ``bennch.plot``
and define a class, see :func:`~bennch.plot.io.classes.files.scan_file`;
packages are imported completely. Plots are named after their class
(:func:`~bennch.plot.view.definition.command_name_of`); two plots of one
source with the same name are an error (ADR 0002).
"""

import importlib
import logging
import os
import pkgutil
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from types import ModuleType

from bennch.plot.io.classes.files import definitions_in, import_file, scan_file
from bennch.plot.io.config import PROJECT_FILENAME, user_config_path, user_view_sources
from bennch.plot.io.config.models import Config, ModuleSource, PathSource, UserConfig, ViewSource
from bennch.plot.view.definition import PlotDefinition

log = logging.getLogger(__name__)

BUILTIN_PACKAGE = "bennch.plot.builtins"
#: Path sources used if ``bennch.yaml`` lists no ``views``.
DEFAULT_PATHS = (".", "plots")


@dataclass(frozen=True)
class ConfiguredSource:
    """
    One plot source of the lookup order, with where it is configured.

    Attributes
    ----------
    entry:
        The source as configured.
    base:
        Directory that relative paths are resolved against.
    origin:
        Where the source is listed (file, environment variable, default).
    implicit:
        A default source: a missing directory is not an error.
    """

    entry: ViewSource
    base: Path
    origin: str
    implicit: bool = False

    @property
    def label(self) -> str:
        "Return the source as written (path or module name)."
        return self.entry.label

    def directory(self) -> Path:
        "Return the directory of a path source, ``~`` and variables expanded."
        assert isinstance(self.entry, PathSource)
        path = Path(os.path.expandvars(os.path.expanduser(self.entry.path)))
        return path if path.is_absolute() else self.base / path


def configured_sources(
    project: Config, user: UserConfig, plots_dirs: Sequence[Path] | None = None
) -> list[ConfiguredSource]:
    """
    Return all plot sources in lookup order.

    ``plots_dirs`` replaces the sources of the project for one invocation.
    The builtins come last, unless they are configured explicitly.
    """
    here = Path(".")
    if plots_dirs:
        sources = [ConfiguredSource(PathSource(path=str(d)), here, "--plots-dir") for d in plots_dirs]
    elif project.views:
        sources = [ConfiguredSource(entry, here, PROJECT_FILENAME) for entry in project.views]
    else:
        sources = [ConfiguredSource(PathSource(path=p), here, "default", implicit=True) for p in DEFAULT_PATHS]
    user_entries, origin = user_view_sources(user)
    user_base = user_config_path().parent if origin == str(user_config_path()) else here
    sources += [ConfiguredSource(entry, user_base, origin) for entry in user_entries]
    if not any(source.entry == ModuleSource(module=BUILTIN_PACKAGE) for source in sources):
        sources.append(ConfiguredSource(ModuleSource(module=BUILTIN_PACKAGE), here, "builtin"))
    return sources


@dataclass(frozen=True)
class PlotEntry:
    """
    One plot definition (or one broken file or source) found in a source.

    Attributes
    ----------
    name:
        Command line name, or the file name for broken files.
    source:
        Label of the source (path or module name as configured).
    origin:
        File path or module name the entry was loaded from.
    cls:
        The definition class, None if ``error`` is set.
    error:
        Why the file could not be loaded.
    shadowed_by:
        ``origin`` of the entry that takes precedence.
    """

    name: str
    source: str
    origin: str
    cls: type[PlotDefinition] | None = None
    error: str | None = None
    shadowed_by: str | None = None

    @property
    def summary(self) -> str:
        "One line description."
        if self.error:
            return self.error
        return self.cls.describe() if self.cls else ""


def _entries_of(module: ModuleType, source: str, origin: str) -> list[PlotEntry]:
    "Return the entries for all definitions in ``module``."
    return [PlotEntry(cls.command_name(), source, origin, cls) for cls in definitions_in(module)]


def _where(entry: PlotEntry) -> str:
    "Return ``<origin>:<class>`` of a plot entry."
    assert entry.cls is not None
    return f"{entry.origin}:{entry.cls.__qualname__}"


def _ambiguity(name: str, entries: Sequence[PlotEntry]) -> str:
    "Return the error message for several plots of one source called ``name``."
    return f"plot name {name!r} is defined more than once: {', '.join(_where(e) for e in entries)}"


def _single(name: str, matches: Sequence[PlotEntry]) -> PlotEntry | None:
    "Return the only match, None without matches; raise if ambiguous."
    if len(matches) > 1:
        raise PlotLoadError(_ambiguity(name, matches))
    return matches[0] if matches else None


def _mark_ambiguous(entries: list[PlotEntry]) -> list[PlotEntry]:
    "Turn plots of one source sharing a name into error entries."
    by_name: dict[str, list[PlotEntry]] = {}
    for entry in entries:
        if entry.cls is not None:
            by_name.setdefault(entry.name, []).append(entry)
    return [
        (
            replace(entry, cls=None, error=_ambiguity(entry.name, by_name[entry.name]))
            if entry.cls is not None and len(by_name[entry.name]) > 1
            else entry
        )
        for entry in entries
    ]


class FileSource:
    """Plot definitions in the Python files of one directory."""

    def __init__(self, label: str, files: Iterable[Path], errors: Iterable[PlotEntry] = ()):
        self.label = label
        self.files = list(files)
        self._errors = list(errors)
        self._scans = {path: scan_file(path) for path in self.files}
        self._loaded: dict[Path, list[PlotEntry]] = {}

    @classmethod
    def from_dir(cls, label: str, directory: Path) -> "FileSource":
        "Collect the ``*.py`` files (except ``_*``) of ``directory``."
        files = sorted(path for path in directory.glob("*.py") if not path.name.startswith("_"))
        return cls(label, files)

    def _load(self, path: Path) -> list[PlotEntry]:
        "Import ``path`` once and return its entries (or an error entry)."
        if path not in self._loaded:
            scan = self._scans[path]
            if scan.error:
                entries = [PlotEntry(path.name, self.label, str(path), error=scan.error)]
            else:
                try:
                    reference = str(PurePosixPath(self.label) / path.name)
                    entries = _entries_of(import_file(path, reference), self.label, str(path))
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    log.warning("cannot load plot file %s: %s", path, exc)
                    entries = [PlotEntry(path.name, self.label, str(path), error=f"{type(exc).__name__}: {exc}")]
            self._loaded[path] = entries
        return self._loaded[path]

    def find(self, name: str) -> PlotEntry | None:
        """
        Return the definition ``name``, importing only matching files.

        Raises :class:`PlotLoadError` if a file naming ``name`` fails to
        load, so that a broken file never silently falls back to a plot of
        the same name in a later source, or if several files define it.
        """
        matches = []
        for path in self.files:
            scan = self._scans[path]
            if scan.error:
                if name in scan.names:
                    raise PlotLoadError(f"{path}: {scan.error}")
                log.warning("cannot check %s for plot definitions: %s", path, scan.error)
            elif scan.candidate and name in scan.names:
                for entry in self._load(path):
                    if entry.error:
                        raise PlotLoadError(f"{path}: {entry.error}")
                    if entry.name == name:
                        matches.append(entry)
        return _single(name, matches)

    def entries(self) -> list[PlotEntry]:
        "Import all candidate files and return their entries in file order."
        result = list(self._errors)
        for path in self.files:
            if self._scans[path].candidate:
                result.extend(self._load(path))
        return _mark_ambiguous(result)

    def names(self) -> list[str]:
        "Return the class-derived names found by the static scan (no imports)."
        scans = [self._scans[path] for path in self.files]
        names = [name for scan in scans if scan.candidate and not scan.error for name in sorted(scan.names)]
        return list(dict.fromkeys(names))


class PackageSource:
    """Plot definitions in an installed package and its public submodules."""

    def __init__(self, package: str):
        self.label = package
        self._entries: list[PlotEntry] | None = None

    def _modules(self) -> list[ModuleType]:
        "Import the package and its public submodules."
        root = importlib.import_module(self.label)
        modules = [root]
        for info in pkgutil.iter_modules(getattr(root, "__path__", []), prefix=f"{self.label}."):
            if not info.name.rsplit(".", 1)[-1].startswith("_"):
                modules.append(importlib.import_module(info.name))
        return modules

    def entries(self) -> list[PlotEntry]:
        "Import the package and return its entries (or one error entry)."
        if self._entries is None:
            try:
                modules = self._modules()
            except Exception as exc:  # pylint: disable=broad-exception-caught
                log.warning("cannot load plot package %s: %s", self.label, exc)
                self._entries = [PlotEntry(self.label, self.label, self.label, error=f"{type(exc).__name__}: {exc}")]
            else:
                entries = [e for module in modules for e in _entries_of(module, self.label, module.__name__)]
                self._entries = _mark_ambiguous(entries)
        return self._entries

    def find(self, name: str) -> PlotEntry | None:
        """
        Return the definition called ``name``.

        Raises :class:`PlotLoadError` if the package cannot be imported or
        defines ``name`` more than once.
        """
        entries = self.entries()
        broken = [e for e in entries if e.error and (e.name == name or e.origin == self.label)]
        if broken:
            raise PlotLoadError(f"{broken[0].origin}: {broken[0].error}")
        return _single(name, [e for e in entries if e.name == name])

    def names(self) -> list[str]:
        "Return the names of all definitions of the package."
        return list(dict.fromkeys(e.name for e in self.entries() if e.cls is not None))


Source = FileSource | PackageSource


class PlotNotFoundError(LookupError):
    """No source defines a plot with the requested name."""


class PlotLoadError(LookupError):
    """A file or package that may define the requested plot fails to load."""


class PlotResolver:
    """Resolve plot names over sources ordered by precedence."""

    def __init__(self, sources: Sequence[Source]):
        self.sources = list(sources)

    def find(self, name: str) -> PlotEntry:
        "Return the entry of the first source defining ``name``."
        for source in self.sources:
            entry = source.find(name)
            if entry is not None:
                log.debug("plot %s found in %s: %s", name, entry.source, entry.origin)
                return entry
        raise PlotNotFoundError(f"no plot named {name!r}; known plots: {', '.join(self.names()) or '(none)'}")

    def names(self) -> list[str]:
        "Return the known names in precedence order (files are not imported)."
        seen: dict[str, None] = {}
        for source in self.sources:
            seen.update(dict.fromkeys(source.names()))
        return list(seen)

    def entries(self) -> list[PlotEntry]:
        "Return all entries in precedence order, marking shadowed ones."
        result = []
        winners: dict[str, PlotEntry] = {}
        for source in self.sources:
            for entry in source.entries():
                if entry.cls is None:
                    result.append(entry)
                    continue
                if entry.name in winners:
                    entry = replace(entry, shadowed_by=winners[entry.name].origin)
                else:
                    winners[entry.name] = entry
                result.append(entry)
        return result


def build_source(configured: ConfiguredSource) -> Source:
    "Return the loader of one configured source."
    if isinstance(configured.entry, ModuleSource):
        return PackageSource(configured.entry.module)
    directory = configured.directory()
    if directory.is_dir():
        return FileSource.from_dir(configured.label, directory)
    if configured.implicit:
        return FileSource(configured.label, [])
    log.warning("plot directory %s (from %s) not found", directory, configured.origin)
    error = PlotEntry(configured.label, configured.label, str(directory), error="directory not found")
    return FileSource(configured.label, [], errors=[error])


def default_sources(project: Config, user: UserConfig, plots_dirs: Sequence[Path] | None = None) -> list[Source]:
    """
    Return the loaders of all plot sources in lookup order.

    ``plots_dirs`` replaces the sources of the project for one invocation.
    """
    return [build_source(configured) for configured in configured_sources(project, user, plots_dirs)]
