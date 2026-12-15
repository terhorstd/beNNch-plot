"Data models for configuration files."

import os
from pathlib import Path

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict


class SourceConfig(BaseModel):
    "Define a source location for the UUID tarballs."

    host: str = Field()
    path: Path | str = Field()


class VarConfig(BaseModel):
    """
    Extractor config for bash stdio stream parsers.

    The found `path`s (wildcards allowed, see man tar) will be directly
    streamed to stdin of `parser` command on the shell.
    """

    path: str
    parser: str
    cast: str = Field(default="str", description="call a transfrom function after loading the value")


class Config(BaseModel):
    """
    Top-level configuration file format (``config.yaml``, read-only).

    The current set is kept separately in ``state.yaml``, see
    :mod:`bennch.plot.io.state`.
    """

    source: SourceConfig = Field(default_factory=SourceConfig.model_validate)
    vars: dict[str, VarConfig] = Field(default_factory=dict)


class ViewsConfig(BaseSettings):
    """
    User settings for ``bennch-plot view``.

    Each field can be overridden by an environment variable with prefix
    ``BENNCH_PLOT_VIEWS_``, e.g. ``BENNCH_PLOT_VIEWS_REPOSITORY``. The
    environment takes precedence over values from the user config file.
    """

    model_config = SettingsConfigDict(env_prefix="BENNCH_PLOT_VIEWS_")

    repository: Path | None = Field(
        default=None, description="directory of plot definition files shared across projects"
    )

    @field_validator("repository", mode="before")
    @classmethod
    def _expand_path(cls, value):
        "Expand ``~`` and environment variables; treat empty strings as unset."
        if value is None or str(value) == "":
            return None
        return Path(os.path.expandvars(os.path.expanduser(str(value))))

    @classmethod
    def settings_customise_sources(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        "Let the environment override values passed in from the config file."
        return env_settings, init_settings


class UserConfig(BaseModel):
    "Per-user configuration file format, see ``load_user_config``."

    views: ViewsConfig = Field(default_factory=ViewsConfig)
