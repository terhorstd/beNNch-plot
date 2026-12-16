"""
Manage the plot sources of a project (ADR 0003).

:class:`PlotSourceManager` knows the effective lookup order of the plot
sources, resolves plots from it, and adds or removes sources. Reading and
writing the configuration files is left to :mod:`bennch.plot.io.config`;
front ends such as the command line only call the manager and present the
results.
"""

import importlib.util
from collections.abc import Callable, MutableSequence, Sequence
from pathlib import Path
from typing import Any

from bennch.plot.io.classes import ConfiguredSource, PlotResolver, build_source, configured_sources
from bennch.plot.io.config import PROJECT_FILENAME, ConfigError, edit_views, load_configs
from bennch.plot.io.config.models import PathSource


class SourceError(ConfigError):
    """A plot source cannot be added or removed."""


class PlotSourceManager:
    """
    The plot sources of the project in the working directory.

    Parameters
    ----------
    plots_dirs:
        Directories replacing the project's sources for this manager (the
        ``--plots-dir`` option); changes still go to the configuration.
    """

    def __init__(self, plots_dirs: Sequence[Path] | None = None):
        self.plots_dirs = list(plots_dirs) if plots_dirs else None
        self._resolver: PlotResolver | None = None

    def sources(self) -> list[ConfiguredSource]:
        "Return all plot sources in lookup order."
        return configured_sources(*load_configs(), self.plots_dirs)

    def resolver(self) -> PlotResolver:
        "Return the resolver over :meth:`sources`, created on first use."
        if self._resolver is None:
            self._resolver = PlotResolver([build_source(configured) for configured in self.sources()])
        return self._resolver

    def add_path(self, directory: str, first: bool = True, user: bool = False) -> Path:
        """
        Add the existing ``directory`` to the plot sources.

        ``bennch.yaml`` stores it as given (relative to ``bennch.yaml``); the
        per-user config (``user``) stores a relative path as absolute path,
        since its relative paths are relative to the user config directory.
        Returns the changed file.
        """
        resolved = ConfiguredSource(PathSource(path=directory), Path("."), PROJECT_FILENAME).directory()
        if not resolved.is_dir():
            raise SourceError(f"directory {directory!r} does not exist")
        if user and resolved == Path(directory) and not resolved.is_absolute():
            directory = str(resolved.absolute())
        return self._add("path", directory, first, user)

    def add_module(self, module: str, first: bool = True, user: bool = False) -> Path:
        """
        Add the installed package ``module`` to the plot sources.

        Goes to ``bennch.yaml``, or the per-user config if ``user`` is set.
        Returns the changed file.
        """
        try:
            found = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            raise SourceError(f"module {module!r} is not installed in this environment")
        return self._add("module", module, first, user)

    def remove(self, source: str, user: bool = False) -> Path:
        """
        Remove the path or module ``source``; returns the changed file.

        For the per-user config a relative path also matches its absolute
        form, as stored by :meth:`add_path`.
        """
        names = {source, str(Path(source).absolute())} if user else {source}

        def change(views: MutableSequence[Any]) -> None:
            for index, item in enumerate(views):
                if isinstance(item, dict) and names & {item.get("path"), item.get("module")}:
                    del views[index]
                    return
            raise SourceError(f"{source!r} is not a plot source in {_target_name(user)}")

        return self._edit(change, user)

    def _add(self, key: str, value: str, first: bool, user: bool) -> Path:
        "Insert the source ``{key: value}`` first or last."

        def change(views: MutableSequence[Any]) -> None:
            if any(isinstance(item, dict) and item.get(key) == value for item in views):
                raise SourceError(f"{key} {value!r} is already a plot source in {_target_name(user)}")
            views.insert(0 if first else len(views), {key: value})

        return self._edit(change, user)

    def _edit(self, change: Callable[[MutableSequence[Any]], None], user: bool) -> Path:
        "Apply ``change`` to the sources; they are re-read afterwards."
        path = edit_views(change, user)
        self._resolver = None
        return path


def _target_name(user: bool) -> str:
    "Return the name of the file changed for ``user``, for messages."
    return "the user config" if user else PROJECT_FILENAME
