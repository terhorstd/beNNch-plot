"""
Options of plot definitions, independent of the command line implementation.

:class:`PlotOption` describes one option of a plot; plots return a list of
them from :meth:`bennch.plot.view.definition.PlotDefinition.options`.

The common options below (:data:`XSCALE`, :data:`YSCALE`) can be imported in
custom plot classes. They help to unify options across different plots. Only
put options here when they are generic and used in different plot types.
"""

import keyword
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

OptionType = type[str] | type[int] | type[float] | type[bool]


def _matches(value: Any, value_type: OptionType) -> bool:
    "Return True if ``value`` fits ``value_type``; an int fits a float."
    if isinstance(value, bool) or value_type is bool:
        return isinstance(value, bool) and value_type is bool
    return isinstance(value, (int, float) if value_type is float else value_type)


class PlotOption(BaseModel):
    """
    A plot-specific option, independent of the command line implementation.

    The value of the option is passed to the plot's ``__init__`` as the keyword
    argument ``name``. On the command line the option is ``--name`` with ``_``
    replaced by ``-``; a ``bool`` option is a flag pair ``--name/--no-name``.

    Attributes
    ----------
    name:
        Keyword argument of ``__init__``; a Python identifier, not a keyword
        and not ``help``.
    help:
        One-line description shown by ``--help``.
    type:
        Type of the value: ``str``, ``int``, ``float`` or ``bool``.
    choices:
        Allowed values of a ``str`` option; any value if not given.
    default:
        Value of type ``type`` used if the option is not given; ``None``
        passes ``None`` (``False`` for ``bool`` options).
    required:
        The option must be given; not allowed together with ``default`` or
        for ``bool`` options.

    Examples
    --------
    >>> PlotOption(name="x_label", help="Label of the x axis.").flag
    '--x-label'
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    help: str = ""
    type: OptionType = str
    choices: tuple[str, ...] | None = None
    default: Any = None
    required: bool = False

    @model_validator(mode="after")
    def check_consistency(self) -> "PlotOption":
        """Reject names, choices and defaults that cannot work together."""
        if not self.name.isidentifier() or keyword.iskeyword(self.name) or self.name == "help":
            raise ValueError(f"name must be a Python identifier other than a keyword or 'help', got {self.name!r}")
        if self.required and self.default is not None:
            raise ValueError(f"option {self.name!r} is required and cannot have a default")
        if self.required and self.type is bool:
            raise ValueError(f"bool option {self.name!r} is a flag and cannot be required")
        if self.default is not None and not _matches(self.default, self.type):
            raise ValueError(f"default {self.default!r} of option {self.name!r} is not of type {self.type.__name__}")
        if self.choices is not None:
            if self.type is not str:
                raise ValueError(f"choices of option {self.name!r} need type str")
            if self.default is not None and self.default not in self.choices:
                raise ValueError(f"default {self.default!r} of option {self.name!r} is not one of {self.choices}")
        return self

    @property
    def flag(self) -> str:
        """Return the command line form, e.g. ``--x-label`` for ``x_label``."""
        return "--" + self.name.replace("_", "-")

    def with_default(self, default: Any) -> "PlotOption":
        """
        Return a validated copy with another default.

        Examples
        --------
        >>> XSCALE.with_default("log").default
        'log'
        """
        return PlotOption(**{**self.model_dump(), "default": default})


# Common options
#
# Axis scales offered by :data:`XSCALE` and :data:`YSCALE`.
SCALES = ("linear", "log")

XSCALE = PlotOption(name="xscale", choices=SCALES, default="linear", help="x-axis scale.")
"""Ready-made ``--xscale`` option; see :meth:`PlotOption.with_default`."""

YSCALE = PlotOption(name="yscale", choices=SCALES, default="linear", help="y-axis scale.")
"""Ready-made ``--yscale`` option; see :meth:`PlotOption.with_default`."""
