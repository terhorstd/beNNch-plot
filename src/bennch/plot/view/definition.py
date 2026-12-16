"""
Contract for plot definitions usable with ``bennch-plot view``.

A plot definition is a subclass of :class:`PlotDefinition` with a non-empty
``name``. Definitions are looked up by that name in three layers (local
directory, cross-project repository, :mod:`bennch.plot.builtins`), see
:mod:`bennch.plot.io.classes`.

This module must not depend on data fetching (``bennch.plot.io``): the
command line fetches the variables a definition asks for and hands them over
as plain dictionaries.
"""

from dataclasses import dataclass
from typing import Any, ClassVar
from uuid import UUID

from matplotlib.axes import Axes
from matplotlib.figure import Figure

from bennch.plot.models import PlotMetadata
from bennch.plot.view.options import PlotOption

Values = dict[UUID, dict[str, Any]]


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

    Subclasses set ``name`` to register themselves; an empty ``name`` marks
    a helper or abstract class that is not listed. Plot-specific command line
    options are declared in :meth:`options` and passed as keyword arguments
    to ``__init__``.

    ``required_variables`` are fetched for every run of the current set,
    ``optional_variables`` (a subset) may be missing and are then ``None``.
    The calling context creates the figure (of size ``figsize``) and passes
    its axes to ``render``, which draws the plot; afterwards the calling
    context adds the set ID and the metadata. ``stem`` is the default output
    file name without extension (``name`` with ``_`` instead of ``-`` if
    empty).
    """

    name: ClassVar[str] = ""
    summary: ClassVar[str] = ""
    figsize: ClassVar[tuple[float, float]] = (6.4, 4.8)
    stem: str = ""  # empty: derived from ``name``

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
