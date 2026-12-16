"Data models for configuration files."

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


#: Supported format versions of the project file ``bennch.yaml``.
SUPPORTED_VERSIONS = ("1.0",)


class PathSource(BaseModel):
    """A directory of plot definition files, as written in the config."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str

    @property
    def label(self) -> str:
        "Return the source as written."
        return self.path


class ModuleSource(BaseModel):
    """An installed package of plot definitions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    module: str

    @property
    def label(self) -> str:
        "Return the module name."
        return self.module


ViewSource = PathSource | ModuleSource


class Config(BaseModel):
    """
    Project configuration file format (``bennch.yaml``, see ADR 0003).

    Holds the data ``source``, the variable extraction (``vars``) and the plot
    sources (``views``, first match wins). ``source`` may be missing in files
    that only list plot sources; commands fetching data use
    :class:`DataConfig`. The current set is kept separately in
    ``state.yaml``, see :mod:`bennch.plot.io.state`.
    """

    version: str = "1.0"
    source: SourceConfig | None = None
    vars: dict[str, VarConfig] = Field(default_factory=dict)
    views: list[ViewSource] = Field(default_factory=list)

    @field_validator("views", mode="before")
    @classmethod
    def _empty_views(cls, value):
        "Treat ``views:`` without entries as an empty list."
        return [] if value is None else value

    @field_validator("version", mode="before")
    @classmethod
    def _check_version(cls, value):
        "Reject unknown format versions with a clear message."
        if str(value) not in SUPPORTED_VERSIONS:
            raise ValueError(f"unsupported format version {value!r}, supported: {', '.join(SUPPORTED_VERSIONS)}")
        return str(value)


class DataConfig(Config):
    """Project configuration with a data ``source``, needed to fetch data."""

    source: SourceConfig


class UserConfig(BaseModel):
    """
    Per-user configuration file format, see ``load_user_config``.

    ``views`` lists plot sources used in every project, after the project's
    own.
    """

    views: list[ViewSource] = Field(default_factory=list)

    @field_validator("views", mode="before")
    @classmethod
    def _empty_views(cls, value):
        "Read an empty ``views:`` as no sources."
        return [] if value is None else value
