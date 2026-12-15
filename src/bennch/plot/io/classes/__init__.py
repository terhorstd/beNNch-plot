"""
Load plot definitions by name from three layers.

Lookup order (first match wins):

1. ``local``: ``./*.py`` and ``./plots/*.py`` of the current directory,
2. ``repository``: the directory configured as ``views.repository`` in the
   per-user config, or by ``BENNCH_PLOT_VIEWS_REPOSITORY``,
3. ``builtin``: the modules of :mod:`bennch.plot.builtins`.

Files of the first two layers are imported only if they import from
``bennch.plot`` and define a class, see
:func:`~bennch.plot.io.classes.files.scan_file`.
For lookup by name the ``name`` of a definition must be a string literal.
"""

import importlib
import logging
import pkgutil
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType

from bennch.plot.io.classes.files import definitions_in, import_file, scan_file
from bennch.plot.io.config import load_user_config
from bennch.plot.io.config.models import UserConfig
from bennch.plot.view.definition import PlotDefinition

log = logging.getLogger(__name__)

LOCAL, REPOSITORY, BUILTIN = "local", "repository", "builtin"
LAYERS = (LOCAL, REPOSITORY, BUILTIN)
BUILTIN_PACKAGE = "bennch.plot.builtins"
LOCAL_PLOTS_SUBDIR = "plots"


@dataclass(frozen=True)
class PlotEntry:
    """
    One plot definition (or one broken file) found in a layer.

    Attributes
    ----------
    name:
        Registry name, or the file name for broken files.
    layer:
        One of :data:`LAYERS`.
    origin:
        File path or module name the entry was loaded from.
    cls:
        The definition class, None if ``error`` is set.
    error:
        Why the file could not be loaded.
    shadowed_by:
        ``"<layer>:<origin>"`` of the entry that takes precedence.
    """

    name: str
    layer: str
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


def _entries_of(module: ModuleType, layer: str, origin: str) -> list[PlotEntry]:
    "Return the entries for all definitions in ``module``."
    return [PlotEntry(cls.name, layer, origin, cls) for cls in definitions_in(module)]


class FileSource:
    """Plot definitions in an ordered list of Python files."""

    def __init__(self, layer: str, files: Iterable[Path], errors: Iterable[PlotEntry] = ()):
        self.layer = layer
        self.files = list(files)
        self._errors = list(errors)
        self._scans = {path: scan_file(path) for path in self.files}
        self._loaded: dict[Path, list[PlotEntry]] = {}

    @classmethod
    def from_dirs(cls, layer: str, dirs: Iterable[Path]) -> "FileSource":
        "Collect the ``*.py`` files (except ``_*``) of ``dirs`` in order."
        files = [
            path
            for directory in dirs
            if directory.is_dir()
            for path in sorted(directory.glob("*.py"))
            if not path.name.startswith("_")
        ]
        return cls(layer, files)

    def _load(self, path: Path) -> list[PlotEntry]:
        "Import ``path`` once and return its entries (or an error entry)."
        if path not in self._loaded:
            scan = self._scans[path]
            if scan.error:
                entries = [PlotEntry(path.name, self.layer, str(path), error=scan.error)]
            else:
                try:
                    entries = _entries_of(import_file(path, self.layer), self.layer, str(path))
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    log.warning("cannot load plot file %s: %s", path, exc)
                    entries = [PlotEntry(path.name, self.layer, str(path), error=f"{type(exc).__name__}: {exc}")]
            self._loaded[path] = entries
        return self._loaded[path]

    def find(self, name: str) -> PlotEntry | None:
        """
        Return the first definition ``name``, importing only matching files.

        Raises :class:`PlotLoadError` if a file naming ``name`` fails to
        load, so that a broken file never silently falls back to a plot of
        the same name in a later layer.
        """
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
                        return entry
        return None

    def entries(self) -> list[PlotEntry]:
        "Import all candidate files and return their entries in file order."
        result = list(self._errors)
        for path in self.files:
            if self._scans[path].candidate:
                result.extend(self._load(path))
        return result

    def names(self) -> list[str]:
        "Return the literal names found by the static scan (no imports)."
        scans = [self._scans[path] for path in self.files]
        return [name for scan in scans if scan.candidate and not scan.error for name in sorted(scan.names)]


class BuiltinSource:
    """Plot definitions shipped in :mod:`bennch.plot.builtins`."""

    layer = BUILTIN

    def __init__(self, package: str = BUILTIN_PACKAGE):
        self.package = package
        self._entries: list[PlotEntry] | None = None

    def entries(self) -> list[PlotEntry]:
        "Import all public submodules and return their entries."
        if self._entries is None:
            pkg = importlib.import_module(self.package)
            self._entries = []
            for info in pkgutil.iter_modules(pkg.__path__, prefix=f"{self.package}."):
                if info.name.rsplit(".", 1)[-1].startswith("_"):
                    continue
                module = importlib.import_module(info.name)
                self._entries.extend(_entries_of(module, self.layer, info.name))
        return self._entries

    def find(self, name: str) -> PlotEntry | None:
        "Return the builtin definition called ``name``."
        return next((e for e in self.entries() if e.name == name), None)

    def names(self) -> list[str]:
        "Return the names of all builtin definitions."
        return [e.name for e in self.entries()]


Source = FileSource | BuiltinSource


class PlotNotFoundError(LookupError):
    """No layer defines a plot with the requested name."""


class PlotLoadError(LookupError):
    """A file that defines the requested plot cannot be loaded."""


class PlotResolver:
    """Resolve plot names over sources ordered by precedence."""

    def __init__(self, sources: Sequence[Source]):
        self.sources = list(sources)

    def find(self, name: str) -> PlotEntry:
        "Return the entry of the first source defining ``name``."
        for source in self.sources:
            entry = source.find(name)
            if entry is not None:
                log.debug("plot %s found in %s: %s", name, entry.layer, entry.origin)
                return entry
        raise PlotNotFoundError(f"no plot named {name!r}; known plots: {', '.join(self.names()) or '(none)'}")

    def names(self) -> list[str]:
        "Return the known names in precedence order without imports."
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
                    first = winners[entry.name]
                    entry = replace(entry, shadowed_by=f"{first.layer}:{first.origin}")
                else:
                    winners[entry.name] = entry
                result.append(entry)
        return result


def default_sources(user_config: UserConfig, plots_dirs: Sequence[Path] | None = None) -> list[Source]:
    """
    Return the local, repository and builtin sources.

    ``plots_dirs`` replaces the default local directories ``.`` and
    ``./plots``.
    """
    local_dirs = list(plots_dirs) if plots_dirs else [Path("."), Path(LOCAL_PLOTS_SUBDIR)]
    sources: list[Source] = [FileSource.from_dirs(LOCAL, local_dirs)]

    repository = user_config.views.repository
    if repository is None:
        sources.append(FileSource(REPOSITORY, []))
    elif repository.is_dir():
        sources.append(FileSource.from_dirs(REPOSITORY, [repository]))
    else:
        log.warning("configured plot repository %s is not a directory", repository)
        error = PlotEntry(str(repository), REPOSITORY, str(repository), error="repository directory not found")
        sources.append(FileSource(REPOSITORY, [], errors=[error]))

    sources.append(BuiltinSource())
    return sources


def default_resolver(plots_dirs: Sequence[Path] | None = None) -> PlotResolver:
    """
    Return the resolver over the local, repository and builtin layers.

    The repository is taken from the per-user config (or its environment
    override); ``plots_dirs`` replaces the local default directories.
    """
    return PlotResolver(default_sources(load_user_config(), plots_dirs))
