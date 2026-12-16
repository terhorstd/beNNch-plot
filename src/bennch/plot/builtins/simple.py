"""Built-in ``simple`` plot: one variable over another, one marker per run."""

from typing import Any

from matplotlib.axes import Axes

from bennch.plot.view.definition import PlotDefinition, Values
from bennch.plot.view.options import XSCALE, YSCALE, PlotOption


class SimplePlot(PlotDefinition):
    """Plot YVAR over XVAR with one marker per run."""

    name = "simple"

    def __init__(self, xvar: str, yvar: str, xscale: str = "linear", yscale: str = "linear"):
        self.xvar, self.yvar = xvar, yvar
        self.xscale, self.yscale = xscale, yscale
        self.required_variables = [xvar, yvar]
        self.stem = f"simple_{xvar}_{yvar}"

    @classmethod
    def options(cls) -> list[PlotOption]:
        """Return the variable and axis scale options."""
        return [
            PlotOption(name="xvar", required=True, help="Variable on the x axis."),
            PlotOption(name="yvar", required=True, help="Variable on the y axis."),
            XSCALE,
            YSCALE,
        ]

    def render(self, ax: Axes, values: Values) -> dict[str, Any]:
        """Draw one marker per run."""
        points = sorted((run[self.xvar], run[self.yvar]) for run in values.values())
        ax.plot([x for x, _ in points], [y for _, y in points], marker="o", linestyle="")
        ax.set(xlabel=self.xvar, ylabel=self.yvar, xscale=self.xscale, yscale=self.yscale)
        return {"xlabel": self.xvar, "ylabel": self.yvar}
