"Configuration module."

import logging
from pathlib import Path

from pydantic import ValidationError

from bennch.plot.config import XDG
from bennch.plot.io import yaml
from bennch.plot.io.config.models import Config, UserConfig, ViewsConfig

log = logging.getLogger(__name__)

DEFAULT_CONFIG_FILENAME = "config.yaml"
APP_NAME = "bennch-plot"


def user_config_path() -> Path:
    "Return the path of the per-user configuration file."
    return XDG(APP_NAME).config_home / DEFAULT_CONFIG_FILENAME


def load_config(filename=DEFAULT_CONFIG_FILENAME) -> Config:
    "Load and parse config from given filename."
    log.debug("loading config from %s", filename)
    with Path(filename).open(encoding="utf8") as infile:
        return Config.model_validate(yaml.load(infile))


def load_user_config(filename: Path | None = None) -> UserConfig:
    """
    Load the per-user configuration (read-only).

    Defaults to ``$XDG_CONFIG_HOME/bennch-plot/config.yaml``. A missing or
    empty file yields the defaults. Environment variables (e.g.
    ``BENNCH_PLOT_VIEWS_REPOSITORY``) override values from the file.
    """
    path = user_config_path() if filename is None else Path(filename)
    data: dict = {}
    if path.is_file():
        log.debug("loading user config from %s", path)
        with path.open(encoding="utf8") as infile:
            data = yaml.load(infile) or {}
    else:
        log.debug("no user config at %s, using defaults", path)
    views = (data.get("views") or {}) if isinstance(data, dict) else None
    if not isinstance(views, dict):
        raise ValueError(f"invalid user config {path}: expected a mapping with a 'views' mapping")
    try:
        # Construct ViewsConfig explicitly so that its environment source
        # applies.
        return UserConfig(views=ViewsConfig(**views))
    except ValidationError as exc:
        raise ValueError(f"invalid user config {path}:\n{exc}") from exc
