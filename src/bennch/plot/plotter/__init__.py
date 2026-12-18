"""
Draw plots defined by plot definitions.

A :class:`Plotter` fetches the data of a plot definition, creates the figure,
lets the definition render into it, attaches the metadata and saves the
result.

Finding and loading plot classes by name is done by
:mod:`bennch.plot.io.classes`. These helpers are used by ``bennch-plot view``
but do not depend on the command line framework.
"""

import logging
from pathlib import Path

import matplotlib.pyplot as plt

from bennch.plot.io.cache import SetCache, cache_key
from bennch.plot.io.classes.files import definition_ref, distribution_of, source_digest
from bennch.plot.io.config import load_config
from bennch.plot.io.state import load_state
from bennch.plot.io.tarball import get_variables
from bennch.plot.models import PlotKey, PlotMetadata, UuidSet
from bennch.plot.view.definition import PlotDefinition, RenderedPlot, Values

log = logging.getLogger(__name__)

SUPPORTED_TYPES = ("png", "pdf", "svg")
METADATA_KEY = "bennch-meta"


class OutputTypeError(ValueError):
    """The requested output file type is unsupported or contradictory."""


class Plotter:
    """
    Render plot definitions and save them as ``file_type``.

    The file type is taken from ``file_type``, else from the suffix of
    ``output``, else PNG; it is checked on construction, so that errors show
    before any data is fetched. Without ``output`` each plot is saved under
    its default stem in the current directory.
    """

    def __init__(self, file_type: str | None = None, output: Path | None = None, dpi: int = 300):
        self.output = output
        self.dpi = dpi
        self.file_type = self.resolve_file_type(file_type)

    def resolve_file_type(self, file_type: str | None) -> str:
        """
        Return the file type from ``file_type``, the output suffix, or png.

        Raises :class:`OutputTypeError` for unsupported types or suffixes and
        for a ``file_type`` that contradicts the suffix.
        """
        if file_type is not None and file_type not in SUPPORTED_TYPES:
            raise OutputTypeError(f"unsupported file type {file_type!r}, use one of {', '.join(SUPPORTED_TYPES)}")
        suffix = self.output.suffix.lstrip(".").lower() if self.output is not None else ""
        if suffix and suffix not in SUPPORTED_TYPES:
            raise OutputTypeError(f"unsupported output suffix .{suffix}, use one of {', '.join(SUPPORTED_TYPES)}")
        if file_type and suffix and file_type != suffix:
            raise OutputTypeError(f"--type {file_type} does not match the output suffix .{suffix}")
        return file_type or suffix or "png"

    def render(self, definition: PlotDefinition, values: Values, set_id: str) -> RenderedPlot:
        """
        Create the figure, let ``definition`` draw into it and attach metadata.

        The set ID is printed along the right edge of the figure and stored,
        together with the UUIDs, the :class:`~bennch.plot.models.PlotKey`
        fields, its ``key`` and the fields returned by
        :meth:`~bennch.plot.view.definition.PlotDefinition.render`, in the
        plot metadata.
        """
        uuids = UuidSet(frozenset(values))
        if uuids.key != set_id:
            raise ValueError(f"values belong to set {uuids.key}, not to {set_id}")
        fig = plt.figure(figsize=definition.figsize, constrained_layout=True)
        ax = fig.add_subplot()
        try:
            extra = definition.render(ax, values)
        except BaseException:
            plt.close(fig)
            raise
        # Just outside the right edge; bbox_inches="tight" includes it on save.
        fig.text(1.0, 0.5, set_id, rotation=90, va="center", ha="left", fontsize=8)
        plot_key = PlotKey(
            definition=definition_ref(type(definition)),
            source_digest=source_digest(type(definition)),
            options=definition.option_values,
            distribution=distribution_of(type(definition)),
        )
        name = definition.command_name()
        reserved = set(PlotMetadata.model_fields) & set(extra)
        if reserved:
            plt.close(fig)
            raise ValueError(
                f"{type(definition).__name__}.render() returned reserved metadata fields: {sorted(reserved)}"
            )
        metadata = PlotMetadata(
            plot=name, setid=set_id, uuids=uuids, **plot_key.model_dump(), key=cache_key(plot_key), **extra
        )
        stem = definition.stem or name.replace("-", "_")
        return RenderedPlot(figure=fig, metadata=metadata, default_stem=stem)

    def save(self, rendered: RenderedPlot) -> Path:
        """
        Save ``rendered`` and close its figure.

        The plot metadata is embedded as ``bennch-meta`` text chunk in PNG
        files only; other formats are written without it.
        """
        path = self.output if self.output is not None else Path(f"{rendered.default_stem}.{self.file_type}")
        metadata = {METADATA_KEY: rendered.metadata.model_dump_json()} if self.file_type == "png" else None
        try:
            rendered.figure.savefig(path, format=self.file_type, dpi=self.dpi, bbox_inches="tight", metadata=metadata)
        finally:
            plt.close(rendered.figure)
        log.info("saved as %s.", path)
        return path

    def plot(self, definition: PlotDefinition) -> Path:
        "Fetch the data of ``definition`` for the current set, render, save."
        config = load_config()
        uset = UuidSet(frozenset(SetCache().load(load_state().current_set.setid)))
        values = get_variables(uset, definition.required_variables, config, optional=definition.optional_variables)
        return self.save(self.render(definition, values, uset.key))
