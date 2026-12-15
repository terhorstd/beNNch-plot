"""Built-in scaling plots over threads, MPI tasks or nodes."""

import logging
import warnings
from typing import Any, ClassVar

import click
from matplotlib.axes import Axes

from bennch.plot.view.definition import PlotDefinition, Values

log = logging.getLogger(__name__)

SCALE_CHOICE = click.Choice(["log", "linear"])

COLORS = {
    "network_construction": "#99DDFF",
    "state_propagation": "#FFAABB",
}
PHASE_COLORS = {
    "phase_update": "#99DDFF",
    "phase_collocate": "#44BB99",
    "phase_communicate": "#BBCC33",
    "phase_deliver": "#EEDD88",
    "phase_omp_sync": "#EE8866",
    "phase_mpi_sync": "#FFAABB",
}


def apply_y_scale(ax, y_scale: str) -> None:
    """Set the y-axis to log or linear; linear axes start at zero."""
    ax.set_yscale(y_scale)
    if y_scale == "linear":
        ax.set_ylim(bottom=0)


class Panel:  # pylint: disable=too-few-public-methods
    """
    One panel (axes) of a scaling plot.

    ``required_variables`` lists the raw variables the panel draws; the data
    passed to :meth:`draw` is already aggregated per x value and contains the
    derived quantities of :meth:`ScalingPlot.compute_derived_quantities`.
    """

    required_variables: ClassVar[list[str]] = []

    def __init__(self, y_scale: str = "log", x_short: str = ""):
        self.y_scale = y_scale
        self.x_short = x_short  # used in the reference-line legend

    def draw(self, ax, data: dict) -> None:
        """Draw the panel into ``ax``."""
        raise NotImplementedError


class RuntimePanel(Panel):  # pylint: disable=too-few-public-methods
    """Network construction and simulation time (stacked)."""

    required_variables = ["py_time_create", "py_time_connect", "time_simulate"]

    def draw(self, ax, data: dict) -> None:
        """Plot network construction and simulation time."""
        log.info("plot runtime...")
        x_values = sorted(data)
        construction = [data[x]["construction_time"] for x in x_values]
        simulation = [data[x]["time_simulate"] for x in x_values]

        ax.fill_between(
            x_values,
            0,
            construction,
            color=COLORS["network_construction"],
            label="Network construction",
        )
        ax.fill_between(
            x_values,
            construction,
            [c + s for c, s in zip(construction, simulation)],
            color=COLORS["state_propagation"],
            label="State propagation",
        )
        apply_y_scale(ax, self.y_scale)
        ax.legend()
        ax.set_ylabel("Wall time [s]")


class RealTimeFactorPanel(Panel):  # pylint: disable=too-few-public-methods
    """Real-time factor with reference lines."""

    required_variables = ["time_simulate", "model_time_sim"]

    def draw(self, ax, data: dict) -> None:
        """Plot the real-time factor and scaling reference lines."""
        log.info("plot runtime-breakdown...")
        x_values = sorted(data)

        sim_factors = []

        for x_value in x_values:
            simulation_time = data[x_value]["time_simulate"]
            model_time = data[x_value]["model_time_sim"]

            if simulation_time is not None and model_time is not None:
                if model_time > 0:
                    sim_factor = simulation_time / model_time
                else:
                    sim_factor = None
            else:
                sim_factor = None

            sim_factors.append(sim_factor)

        ax.plot(
            x_values,
            sim_factors,
            marker="x",
            label="State propagation",
            color=COLORS["state_propagation"],
            linewidth=0,
        )
        ax.axhline(
            y=1,
            color="gray",
            linestyle="--",
            linewidth=1,
        )

        ax.axhline(
            y=0.5,
            color="gray",
            linestyle="--",
            linewidth=1,
        )
        valid_points = [
            (x_value, factor) for x_value, factor in zip(x_values, sim_factors) if factor is not None and factor > 0
        ]

        if valid_points:
            x0, y0 = valid_points[0]
            x_diag = [x_values[0], x_values[-1]]

            ax.plot(
                x_diag,
                [y0 * x0 / x for x in x_diag],
                color="gray",
                linestyle="-",
                linewidth=1,
                label=rf"{self.x_short}$^{{-1}}$",
            )

        apply_y_scale(ax, self.y_scale)
        ax.legend(loc="upper right")
        ax.set_ylabel("Real-time factor")


class PhaseFractionsPanel(Panel):  # pylint: disable=too-few-public-methods
    """Relative wall time of the simulation phases (detailed timers)."""

    required_variables = [
        "time_update",
        "time_collocate_spike_data",
        "time_communicate_spike_data",
        "time_deliver_spike_data",
        "time_omp_synchronization_simulation",
        "time_mpi_synchronization",
    ]

    def draw(self, ax, data: dict) -> None:
        """Plot the phase fractions as stacked areas."""
        log.info("plot fractions...")
        x_values = sorted(data)
        fill_height = [0] * len(x_values)
        phase_variables = [
            "phase_update",
            "phase_collocate",
            "phase_communicate",
            "phase_deliver",
            "phase_omp_sync",
            "phase_mpi_sync",
        ]
        for variable in phase_variables:
            y = [data[x][variable] * 100 for x in x_values]

            upper_height = [fill_height[i] + y[i] for i in range(len(y))]

            ax.fill_between(
                x_values,
                fill_height,
                upper_height,
                color=PHASE_COLORS[variable],
                label=variable,
            )

            fill_height = upper_height
            ax.set_ylim(0, 100)
            ax.legend(loc="upper center", bbox_to_anchor=(1.02, 0.5))
        ax.set_ylabel("Relative wall time [%]")


class ScalingPlot(PlotDefinition):
    """
    Scaling plot: runtime, real-time factor and (if available) phase panels.

    Subclasses set the x-axis variable. The required variables are the x-axis
    variable plus the variables of all panels; the detailed timers of the
    phase panel are optional.
    """

    figsize = (12, 9)
    x_variable = ""
    x_label = ""
    x_short = ""  # used in the reference-line legend

    detailed_timer_variables = PhaseFractionsPanel.required_variables

    def __init__(self, x_scale: str = "log", y_scale: str = "log"):
        for name, value in (("x_scale", x_scale), ("y_scale", y_scale)):
            if value not in ("log", "linear"):
                raise ValueError(f"{name} must be 'log' or 'linear', got {value!r}")
        self.x_scale = x_scale
        self.y_scale = y_scale

    @classmethod
    def options(cls) -> list[click.Parameter]:
        """Return the axis scale options."""
        return [
            click.Option(
                ["--xscale", "x_scale"], type=SCALE_CHOICE, default="log", show_default=True, help="x-axis scale."
            ),
            click.Option(
                ["--yscale", "y_scale"], type=SCALE_CHOICE, default="log", show_default=True, help="y-axis scale."
            ),
        ]

    @property
    def required_variables(self) -> list[str]:  # type: ignore[override]
        """Return the x-axis variable and the variables of all panels."""
        panels = (RuntimePanel, RealTimeFactorPanel, PhaseFractionsPanel)
        variables = [self.x_variable] + [v for panel in panels for v in panel.required_variables]
        return list(dict.fromkeys(v for v in variables if v))

    @property
    def optional_variables(self) -> list[str]:  # type: ignore[override]
        """Detailed timers may be missing in older runs."""
        return self.detailed_timer_variables

    def has_detailed_timers(self, data):
        """Return True if every x value has all detailed timer values."""
        return all(
            values.get(variable) is not None for values in data.values() for variable in self.detailed_timer_variables
        )

    def aggregate(self, data):
        """Aggregate by the x-axis variable and take averages."""
        log.info("aggregate by %s...", self.x_variable)
        grouped: dict[int, list[dict[str, float | None]]] = {}
        for run in data.values():
            x_value = int(run[self.x_variable])
            if x_value not in grouped:
                grouped[x_value] = []
            grouped[x_value].append(run)
        averaged: dict[int, dict[str, float | None]] = {}
        for x_value, runs in grouped.items():
            averaged[x_value] = {}
            for variable in self.required_variables:
                values = [run[variable] for run in runs if run.get(variable) is not None]  # type: ignore[list-item]
                if values:
                    averaged[x_value][variable] = sum(values) / len(values)  # type: ignore
                else:
                    averaged[x_value][variable] = None
        return averaged

    def compute_derived_quantities(self, data, detailed_timers):
        """Do the necessary computations to plot."""
        log.info("compute derived quantities...")
        for values in data.values():
            if values["py_time_create"] is not None and values["py_time_connect"] is not None:
                values["construction_time"] = values["py_time_create"] + values["py_time_connect"]
            else:
                values["construction_time"] = None

            if not detailed_timers:
                continue

            values["time_communicate_spike_data"] = (
                values["time_communicate_spike_data"] - values["time_mpi_synchronization"]
            )

            values["phase_total"] = sum(values[variable] for variable in self.detailed_timer_variables)

            values["phase_update"] = values["time_update"] / values["phase_total"]
            values["phase_collocate"] = values["time_collocate_spike_data"] / values["phase_total"]
            values["phase_communicate"] = values["time_communicate_spike_data"] / values["phase_total"]
            values["phase_deliver"] = values["time_deliver_spike_data"] / values["phase_total"]
            values["phase_omp_sync"] = values["time_omp_synchronization_simulation"] / values["phase_total"]
            values["phase_mpi_sync"] = values["time_mpi_synchronization"] / values["phase_total"]

        return data

    def apply_x_scale(self, ax, x):
        """Log (base 2) or linear x-axis, one integer tick per data point."""
        if self.x_scale == "log":
            ax.set_xscale("log", base=2)
        else:
            ax.set_xscale("linear")
        ax.set_xticks(x)
        ax.set_xticklabels([str(int(v)) for v in x])
        ax.minorticks_off()
        ax.margins(x=0)

    def plot(self, data, set_id):
        """
        Render and save as ``<stem>.png``.

        .. deprecated::
            Use ``bennch-plot view save`` or
            :class:`bennch.plot.plotter.Plotter`.
        """
        warnings.warn("plot() is deprecated, use Plotter", FutureWarning, stacklevel=2)
        # pylint: disable=import-outside-toplevel
        from bennch.plot.plotter import Plotter

        plotter = Plotter("png")
        rendered = plotter.render(self, data, set_id)
        plotter.save(rendered)
        return rendered.figure

    def render(self, ax: Axes, values: Values) -> dict[str, Any]:
        """Draw runtime, real-time factor and (if available) phase panels."""
        log.info("Plot %s...", type(self).__name__)
        data = self.aggregate(values)
        detailed_timers = self.has_detailed_timers(data)
        data = self.compute_derived_quantities(data, detailed_timers)

        x_values = sorted(data)

        fig = ax.figure
        # matplotlib-stubs lack Axes.get_subplotspec (available at runtime)
        slot = ax.get_subplotspec()  # type: ignore[attr-defined]
        spec = slot.subgridspec(2, 2, width_ratios=[1, 1], height_ratios=[3, 1])
        ax.remove()

        ax1 = fig.add_subplot(spec[:, 0])
        ax2 = fig.add_subplot(spec[0, 1])
        axes = [ax1, ax2]

        RuntimePanel(self.y_scale).draw(ax1, data)
        RealTimeFactorPanel(self.y_scale, self.x_short).draw(ax2, data)
        ax1.set_xlabel(self.x_label)

        if detailed_timers:
            # The phase fractions panel only exists with detailed timers;
            # otherwise the lower right of the figure stays empty.
            ax3 = fig.add_subplot(spec[1, 1])
            axes.append(ax3)
            PhaseFractionsPanel().draw(ax3, data)
            ax3.set_xlabel(self.x_label)

        for axis in axes:
            self.apply_x_scale(axis, x_values)
        return {"data": data, "xlabel": self.x_label}


class ThreadScalingPlot(ScalingPlot):
    """Scaling plot with number of threads on the x-axis."""

    name = "thread-scaling"
    stem = "thread_scaling_plot"
    x_variable = "local_num_threads"
    x_label = "Number of Threads"
    x_short = "#threads"


class TaskScalingPlot(ScalingPlot):
    """Scaling plot with number of MPI tasks on the x-axis."""

    name = "task-scaling"
    stem = "task_scaling_plot"
    x_variable = "tasks_per_node"
    x_label = "Number of MPI tasks per node"
    x_short = "#tasks"


class NodeScalingPlot(ScalingPlot):
    """Scaling plot with number of nodes on the x-axis."""

    name = "node-scaling"
    stem = "node_scaling_plot"
    x_variable = "num_nodes"
    x_label = "Number of Nodes"
    x_short = "#nodes"


SCALING_PLOT_CLASSES: tuple[type[ScalingPlot], ...] = (
    NodeScalingPlot,
    TaskScalingPlot,
    ThreadScalingPlot,
)


def detect_scaling_plot(probe):
    """Pick the plot class whose x-axis variable varies across the runs.

    ``probe`` maps each UUID to the values of the x-axis variables of the
    classes in ``SCALING_PLOT_CLASSES``.
    """
    distinct = {
        cls.x_variable: {run.get(cls.x_variable) for run in probe.values()} - {None} for cls in SCALING_PLOT_CLASSES
    }
    for variable, values in distinct.items():
        log.info("%s takes values %s", variable, sorted(values))

    varying = [cls for cls in SCALING_PLOT_CLASSES if len(distinct[cls.x_variable]) > 1]
    if not varying:
        raise ValueError(
            "None of " + ", ".join(distinct) + " varies across the runs in this set, so there is nothing to scale over."
        )
    if len(varying) > 1:
        log.warning(
            "Several layout variables vary (%s); choosing %s by priority nodes > tasks > threads.",
            ", ".join(cls.x_variable for cls in varying),
            varying[0].__name__,
        )
    log.info("Detected %s", varying[0].__name__)
    return varying[0]
