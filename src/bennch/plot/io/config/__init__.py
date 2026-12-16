"""
Configuration files: the project file ``bennch.yaml`` and the per-user config.

``bennch.yaml`` (ADR 0003) replaces the former project file ``config.yaml``,
which is still read, with a ``FutureWarning``, if ``bennch.yaml`` does not
exist. Reading never writes a file; only setup commands change ``bennch.yaml``
or the per-user config, through :func:`edit_project_config` and
:func:`edit_user_config`, in round-trip mode so that comments and formatting
are kept.
"""

import logging
import os
import re
import warnings
from collections.abc import Callable, MutableSequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from bennch.plot.config import XDG
from bennch.plot.io import yaml
from bennch.plot.io.config.models import SUPPORTED_VERSIONS, Config, DataConfig, PathSource, UserConfig, ViewSource

log = logging.getLogger(__name__)


class ConfigError(ValueError):
    """A configuration file is incomplete, invalid or cannot be changed."""


#: Project configuration file in the working directory.
PROJECT_FILENAME = "bennch.yaml"
#: Former project configuration file, still read with a warning.
LEGACY_PROJECT_FILENAME = "config.yaml"
#: Per-user configuration file in the XDG config directory.
USER_CONFIG_FILENAME = "config.yaml"
#: Application name for XDG directories.
APP_NAME = "bennch-plot"
#: Plot directories (``os.pathsep`` separated); replaces the user ``views``.
VIEWS_PATH_VARIABLE = "BENNCH_PLOT_VIEWS_PATH"


def user_config_path() -> Path:
    "Return the path of the per-user configuration file."
    return XDG(APP_NAME).config_home / USER_CONFIG_FILENAME


def project_config_path() -> Path | None:
    """
    Return the project configuration file of the working directory.

    ``bennch.yaml`` if it exists (with a warning if ``config.yaml`` exists as
    well), else ``config.yaml`` with a ``FutureWarning``, else None.
    """
    project, legacy = Path(PROJECT_FILENAME), Path(LEGACY_PROJECT_FILENAME)
    if project.is_file():
        if legacy.is_file():
            log.warning("%s is ignored, %s is used", legacy, project)
        return project
    if legacy.is_file():
        warnings.warn(
            f"{legacy} is deprecated, run `bennch-plot config migrate` to create {project}",
            FutureWarning,
            stacklevel=2,
        )
        return legacy
    return None


def _read(path: Path) -> Any:
    "Return the YAML content of ``path`` (None if empty)."
    log.debug("loading config from %s", path)
    with path.open(encoding="utf8") as infile:
        return yaml.load(infile)


def load_project_config() -> Config:
    "Load the project configuration; defaults if there is no project file."
    path = project_config_path()
    if path is None:
        return Config()
    try:
        return Config.model_validate(_read(path) or {})
    except ValidationError as exc:
        raise ConfigError(f"invalid project config {path}:\n{exc}") from exc


def load_config() -> DataConfig:
    "Load the project configuration for fetching data (``source`` required)."
    config = load_project_config()
    if config.source is None:
        raise ConfigError(f"no data `source` configured, add it to {PROJECT_FILENAME}")
    return DataConfig.model_validate(config.model_dump())


def load_user_config(filename: Path | None = None) -> UserConfig:
    """
    Load the per-user configuration (read-only).

    Defaults to ``$XDG_CONFIG_HOME/bennch-plot/config.yaml``. A missing or
    empty file yields the defaults. The environment overrides its plot
    sources, see :func:`user_view_sources`.
    """
    path = user_config_path() if filename is None else Path(filename)
    data: Any = {}
    if path.is_file():
        data = _read(path) or {}
    else:
        log.debug("no user config at %s, using defaults", path)
    if not isinstance(data, dict):
        raise ConfigError(f"invalid user config {path}: expected a mapping")
    try:
        return UserConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"invalid user config {path}:\n{exc}") from exc


def load_configs() -> tuple[Config, UserConfig]:
    "Load the project and the per-user configuration."
    return load_project_config(), load_user_config()


def user_view_sources(user_config: UserConfig) -> tuple[list[ViewSource], str]:
    """
    Return the per-user plot sources and where they come from.

    ``$BENNCH_PLOT_VIEWS_PATH`` (``os.pathsep`` separated) replaces the
    ``views`` of the user config.
    """
    if VIEWS_PATH_VARIABLE in os.environ:
        paths = [p for p in os.environ[VIEWS_PATH_VARIABLE].split(os.pathsep) if p]
        return [PathSource(path=p) for p in paths], f"${VIEWS_PATH_VARIABLE}"
    return list(user_config.views), str(user_config_path())


#: Start of a block scalar (``|``, ``>``); trailing spaces inside are content.
_BLOCK_SCALAR_START = re.compile(r"(?:^\s*|[:-]\s+)[|>][-+0-9]*\s*(#.*)?$")


def _strip_folding_spaces(text: str) -> str:
    r"""
    Remove the trailing spaces ruamel leaves where it folds long plain scalars.

    Lines inside block scalars are kept unchanged.

    Examples
    --------
    >>> _strip_folding_spaces("a: one \n  two\nb: |\n  kept \n")
    'a: one\n  two\nb: |\n  kept \n'
    """
    result = []
    block_indent: int | None = None
    for line in text.splitlines(keepends=True):
        indent = len(line) - len(line.lstrip(" "))
        if block_indent is not None and (indent > block_indent or not line.strip()):
            result.append(line)
            continue
        block_indent = indent if _BLOCK_SCALAR_START.search(line.rstrip("\n")) else None
        result.append(re.sub(r" +(?=\n?$)", "", line))
    return "".join(result)


def _round_trip_yaml() -> YAML:
    "Return a YAML instance for editing configuration files in place."
    editor = YAML()
    editor.preserve_quotes = True
    editor.indent(mapping=2, sequence=4, offset=2)
    return editor


def _write_validated(path: Path, data: CommentedMap, editor: YAML, model: type[BaseModel] = Config) -> None:
    "Validate ``data`` as ``model`` and write it to ``path``."
    try:
        model.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"refusing to write an invalid {path}:\n{exc}") from exc
    with path.open("w", encoding="utf8") as outfile:
        editor.dump(data, outfile, transform=_strip_folding_spaces)


def _load_mapping(path: Path, editor: YAML) -> CommentedMap:
    "Load ``path`` in round-trip mode; an empty file is an empty mapping."
    with path.open(encoding="utf8") as infile:
        data = editor.load(infile)
    if data is None:
        return CommentedMap()
    if not isinstance(data, CommentedMap):
        raise ConfigError(f"{path} must contain a mapping, not {type(data).__name__}")
    return data


def _ensure_version(data: CommentedMap) -> None:
    "Insert the current format version at the top if ``data`` has none."
    if "version" not in data:
        data.insert(0, "version", DoubleQuotedScalarString(SUPPORTED_VERSIONS[-1]))


def edit_project_config(change: Callable[[CommentedMap], None]) -> Path:
    """
    Apply ``change`` to ``bennch.yaml`` in round-trip mode and save it.

    Creates the file (with ``version``) if needed. Refuses to create it next
    to a ``config.yaml``, which would then be ignored; migrate first.
    """
    path = Path(PROJECT_FILENAME)
    editor = _round_trip_yaml()
    if path.is_file():
        data = _load_mapping(path, editor)
    elif Path(LEGACY_PROJECT_FILENAME).is_file():
        raise ConfigError(f"{LEGACY_PROJECT_FILENAME} exists, run `bennch-plot config migrate` first")
    else:
        data = CommentedMap()
    _ensure_version(data)
    change(data)
    _write_validated(path, data, editor)
    return path


def edit_user_config(change: Callable[[CommentedMap], None]) -> Path:
    """
    Apply ``change`` to the per-user config in round-trip mode and save it.

    Creates the file and its directory if needed.
    """
    path = user_config_path()
    editor = _round_trip_yaml()
    data = _load_mapping(path, editor) if path.is_file() else CommentedMap()
    change(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_validated(path, data, editor, UserConfig)
    return path


def _views_of(data: CommentedMap) -> CommentedSeq:
    "Return the ``views`` list of ``data``, created if missing."
    if data.get("views") is None:
        data["views"] = CommentedSeq()
    return data["views"]


def edit_views(change: Callable[[MutableSequence[Any]], None], user: bool = False) -> Path:
    """
    Apply ``change`` to the ``views`` list of a configuration file.

    ``change`` receives the list of sources (mappings such as
    ``{"path": DIR}``) and changes it in place. The file is ``bennch.yaml``,
    or the per-user config if ``user`` is set; see :func:`edit_project_config`
    and :func:`edit_user_config`. Returns the changed file.
    """
    if user and VIEWS_PATH_VARIABLE in os.environ:
        log.warning("$%s is set and replaces the views of the user config", VIEWS_PATH_VARIABLE)

    def change_views(data: CommentedMap) -> None:
        change(_views_of(data))

    return edit_user_config(change_views) if user else edit_project_config(change_views)


def migrate_project_config() -> Path:
    """
    Create ``bennch.yaml`` from ``config.yaml``, keeping its comments.

    Adds ``version``; ``config.yaml`` is left in place.
    """
    project, legacy = Path(PROJECT_FILENAME), Path(LEGACY_PROJECT_FILENAME)
    if project.exists():
        raise ConfigError(f"{project} exists already")
    if not legacy.is_file():
        raise ConfigError(f"no {legacy} to migrate")
    editor = _round_trip_yaml()
    data = _load_mapping(legacy, editor)
    _ensure_version(data)
    _write_validated(project, data, editor)
    return project
