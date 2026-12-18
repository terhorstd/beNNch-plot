"""
Contract for plot definitions usable with ``bennch-plot view``.

A plot definition is a non-abstract subclass of :class:`PlotDefinition`. Its
command line name is derived from the class name (:func:`command_name_of`);
definitions are looked up by that name in three layers (local directory,
cross-project repository, :mod:`bennch.plot.builtins`), see
:mod:`bennch.plot.io.classes` and ADR 0002.

This module must not depend on data fetching (``bennch.plot.io``): the
command line fetches the variables a definition asks for and hands them over
as plain dictionaries.
"""

import inspect
import re
from dataclasses import dataclass
from typing import Any, ClassVar
from uuid import UUID

from matplotlib.axes import Axes
from matplotlib.figure import Figure

from bennch.plot.models import PlotMetadata
from bennch.plot.view.options import PlotOption

Values = dict[UUID, dict[str, Any]]

#: Positions between words of a CamelCase name.
_WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def command_name_of(class_name: str) -> str:
    """
    Return the command line name of a plot class called ``class_name``.

    Kebab-case of the class name without a trailing ``Plot``.

    Examples
    --------
    >>> command_name_of("ThreadScalingPlot")
    'thread-scaling'
    >>> command_name_of("HPCBenchmark_Plot")
    'hpc-benchmark'
    """
    stem = class_name.removesuffix("Plot") or class_name
    return re.sub(r"[-_]+", "-", _WORD_BOUNDARY.sub("-", stem)).strip("-").lower()


@dataclass(frozen=True)
class RenderedPlot:
    """
    A finished figure with its metadata, ready to be saved.

    Created by the calling context (:meth:`bennch.plot.plotter.Plotter.render`)
    around :meth:`PlotDefinition.render`.

    Attributes
    ----------
    figure:
        The finished figure; it is not saved yet.
    metadata:
        Embedded as ``bennch-meta`` in formats that support it (PNG).
    default_stem:
        File name without extension, used if no output path is given.
    """

    figure: Figure
    metadata: PlotMetadata
    default_stem: str


class PlotDefinition:
    """
    Base class of all plots usable by ``bennch-plot view save <name>``.

    Every subclass is a plot, named on the command line by
    :meth:`command_name`. Abstract bases are declared in the class statement,
    ``class Base(PlotDefinition, abstract=True)``; the marker is not
    inherited. Plot-specific command line options are declared in
    :meth:`options` and passed as keyword arguments to ``__init__``; the
    values an instance was created with are kept in ``option_values``.

    ``required_variables`` are fetched for every run of the current set,
    ``optional_variables`` (a subset) may be missing and are then ``None``.
    The calling context creates the figure (of size ``figsize``) and passes
    its axes to ``render``, which draws the plot; afterwards the calling
    context adds the set ID and the metadata. ``stem`` is the default output
    file name without extension (the command name with ``_`` instead of
    ``-`` if empty).
    """

    abstract: ClassVar[bool] = True
    summary: ClassVar[str] = ""
    figsize: ClassVar[tuple[float, float]] = (6.4, 4.8)
    stem: str = ""  # empty: derived from the command name
    option_values: dict[str, Any]

    def __init_subclass__(cls, abstract: bool = False, **kwargs: Any) -> None:
        """Set ``abstract`` for this class only, from the class statement."""
        super().__init_subclass__(**kwargs)
        cls.abstract = abstract

    def __new__(cls, *args: Any, **kwargs: Any) -> "PlotDefinition":
        """Record the ``__init__`` arguments as ``option_values``."""
        instance = super().__new__(cls)
        instance.option_values = {}
        if cls.__init__ is not object.__init__:
            try:
                bound = inspect.signature(cls.__init__).bind(instance, *args, **kwargs)
            except TypeError:
                pass  # __init__ reports the wrong arguments
            else:
                bound.apply_defaults()
                instance.option_values = dict(list(bound.arguments.items())[1:])
        return instance

    @classmethod
    def command_name(cls) -> str:
        """Return the command line name, see :func:`command_name_of`."""
        return command_name_of(cls.__name__)

    required_variables: list[str] = []
    optional_variables: list[str] = []

    @classmethod
    def options(cls) -> list[PlotOption]:
        """Return the plot-specific options, passed to ``__init__`` by name."""
        return []

    @classmethod
    def describe(cls) -> str:
        """Return ``summary`` or the first line of the class docstring."""
        if cls.summary:
            return cls.summary
        doc = (cls.__doc__ or "").strip()
        return doc.splitlines()[0] if doc else ""

    def render(self, ax: Axes, values: Values) -> dict[str, Any]:
        """
        Draw the plot of ``values`` into ``ax``.

        Plots needing several panels may subdivide ``ax``, e.g. with
        ``ax.get_subplotspec().subgridspec(...)``. Returns additional fields
        for the plot metadata (may be empty).
        """
        raise NotImplementedError
