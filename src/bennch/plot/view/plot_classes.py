"""Plot classes."""

import logging

import matplotlib.pyplot as plt
from matplotlib import gridspec

from bennch.plot.models import PlotMetadata, UuidSet

log = logging.getLogger(__name__)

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


class BaseScalingPlot:
    """Shared scaling plot logic."""

    name = "scaling_plot"  # output filename without extension
    x_variable = ""
    x_label = ""
    x_short = ""  # used in the reference-line legend
    required_variables: list[str] = []

    def __init__(self, x_scale: str, y_scale: str):
        for name, value in (("x_scale", x_scale), ("y_scale", y_scale)):
            if value not in ("log", "linear"):
                raise ValueError(f"{name} must be 'log' or 'linear', got {value!r}")
        self.x_scale = x_scale
        self.y_scale = y_scale

    # detailed timers.
    detailed_timer_variables = [
        "time_update",
        "time_collocate_spike_data",
        "time_communicate_spike_data",
        "time_deliver_spike_data",
        "time_omp_synchronization_simulation",
        "time_mpi_synchronization",
    ]

    def has_detailed_timers(self, data):
        """Return True if every thread count has all detailed timer values."""
        return all(
            values.get(variable) is not None for values in data.values() for variable in self.detailed_timer_variables
        )

    def aggregate(self, data):
        """Aggregate by the x-axis variable and take averages."""
        log.info("aggregate by %s...", self.x_variable)
        grouped: dict[int, list[dict[str, float | None]]] = {}
        for run in data.values():
            threads = int(run[self.x_variable])
            if threads not in grouped:
                grouped[threads] = []
            grouped[threads].append(run)
        averaged: dict[int, dict[str, float | None]] = {}
        for threads, runs in grouped.items():
            averaged[threads] = {}
            for variable in self.required_variables:
                values = [run[variable] for run in runs if run.get(variable) is not None]  # type: ignore[list-item]
                if values:
                    averaged[threads][variable] = sum(values) / len(values)  # type: ignore
                else:
                    averaged[threads][variable] = None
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

    def apply_y_scale(self, ax):
        """Set the y-axis to log or linear; linear axes start at zero."""
        ax.set_yscale(self.y_scale)
        if self.y_scale == "linear":
            ax.set_ylim(bottom=0)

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

    def plot_runtime(self, ax, data):
        """Plot network construction and simulation time."""
        log.info("plot runtime...")
        threads = sorted(data)
        construction = [data[t]["construction_time"] for t in threads]
        simulation = [data[t]["time_simulate"] for t in threads]

        ax.fill_between(
            threads,
            0,
            construction,
            color=COLORS["network_construction"],
            label="Network construction",
        )
        ax.fill_between(
            threads,
            construction,
            [c + s for c, s in zip(construction, simulation)],
            color=COLORS["state_propagation"],
            label="State propagation",
        )
        self.apply_y_scale(ax)
        ax.legend()

    def plot_runtime_breakdown(self, ax, data):
        """Plot the real-time factor and scaling reference lines."""
        log.info("plot runtime-breakdown...")
        threads = sorted(data)

        sim_factors = []

        for thread in threads:
            simulation_time = data[thread]["time_simulate"]
            model_time = data[thread]["model_time_sim"]

            if simulation_time is not None and model_time is not None:
                if model_time > 0:
                    sim_factor = simulation_time / model_time
                else:
                    sim_factor = None
            else:
                sim_factor = None

            sim_factors.append(sim_factor)

        ax.plot(
            threads,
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
            (thread, factor) for thread, factor in zip(threads, sim_factors) if factor is not None and factor > 0
        ]

        if valid_points:
            x0, y0 = valid_points[0]
            x_diag = [threads[0], threads[-1]]

            ax.plot(
                x_diag,
                [y0 * x0 / x for x in x_diag],
                color="gray",
                linestyle="-",
                linewidth=1,
                label=rf"{self.x_short}$^{{-1}}$",
            )

        self.apply_y_scale(ax)
        ax.legend(loc="upper right")

    def plot_fractions(self, ax, data):
        """Plot function for the fractioned plot."""
        log.info("plot fractions...")
        threads = sorted(data)
        fill_height = [0] * len(threads)
        phase_variables = [
            "phase_update",
            "phase_collocate",
            "phase_communicate",
            "phase_deliver",
            "phase_omp_sync",
            "phase_mpi_sync",
        ]
        for variable in phase_variables:
            y = [data[t][variable] * 100 for t in threads]

            upper_height = [fill_height[i] + y[i] for i in range(len(y))]

            ax.fill_between(
                threads,
                fill_height,
                upper_height,
                color=PHASE_COLORS[variable],
                label=variable,
            )

            fill_height = upper_height
            ax.set_ylim(0, 100)
            ax.legend(loc="upper center", bbox_to_anchor=(1.02, 0.5))

    def plot(self, data, set_id):
        """Execute the plot using other functions."""
        log.info("Plot %s...", type(self).__name__)
        uuids = UuidSet(frozenset(data))
        assert set_id == uuids.key
        data = self.aggregate(data)
        detailed_timers = self.has_detailed_timers(data)
        data = self.compute_derived_quantities(data, detailed_timers)

        threads = sorted(data)

        fig = plt.figure(figsize=(12, 9), constrained_layout=True)

        spec = gridspec.GridSpec(
            ncols=2,
            nrows=2,
            figure=fig,
            width_ratios=[1, 1],
            height_ratios=[3, 1],
        )

        ax1 = fig.add_subplot(spec[:, 0])
        ax2 = fig.add_subplot(spec[0, 1])
        axes = [ax1, ax2]

        self.plot_runtime(ax1, data)
        self.plot_runtime_breakdown(ax2, data)

        ax1.set_ylabel("Wall time [s]")
        ax2.set_ylabel("Real-time factor")
        ax1.set_xlabel(self.x_label)

        if detailed_timers:
            # The phase fractions panel only exists with detailed timers;
            # otherwise the lower right of the figure stays empty.
            ax3 = fig.add_subplot(spec[1, 1])
            axes.append(ax3)

            self.plot_fractions(ax3, data)

            ax3.set_ylabel("Relative wall time [%]")
            ax3.set_xlabel(self.x_label)

        for ax in axes:
            self.apply_x_scale(ax, threads)
        fig.text(
            0.99,
            0.5,
            f"SetID: {set_id}",
            rotation=90,
            va="center",
            ha="right",
            fontsize=8,
        )
        meta = PlotMetadata(  # type: ignore[call-arg]
            plot=self.__class__.name, setid=uuids.key, uuids=uuids, data=data, xlabel=self.x_label
        )
        fig.savefig(f"{self.name}.png", dpi=300, bbox_inches="tight", metadata={"bennch-meta": meta.model_dump_json()})
        return fig


class ThreadScalingPlot(BaseScalingPlot):
    """Scaling plot with number of threads on the x-axis."""

    name = "thread_scaling_plot"
    x_variable = "local_num_threads"
    x_label = "Number of Threads"
    x_short = "#threads"

    required_variables = [
        "local_num_threads",
        "threads_per_task",
        "py_time_create",
        "py_time_connect",
        "time_simulate",
        "model_time_sim",
        "time_update",
        "time_collocate_spike_data",
        "time_communicate_spike_data",
        "time_deliver_spike_data",
        "time_omp_synchronization_simulation",
        "time_mpi_synchronization",
    ]


class TaskScalingPlot(BaseScalingPlot):
    """Scaling plot with number of MPI tasks on the x-axis."""

    name = "task_scaling_plot"
    x_variable = "tasks_per_node"
    x_label = "Number of MPI tasks per node"
    x_short = "#tasks"

    required_variables = [
        "local_num_threads",
        "threads_per_task",
        "num_nodes",
        "model_time_sim",
        "time_simulate",
        "py_time_create",
        "py_time_connect",
        "time_update",
        "time_collocate_spike_data",
        "time_communicate_spike_data",
        "time_deliver_spike_data",
        "time_omp_synchronization_simulation",
        "time_mpi_synchronization",
    ]


class NodeScalingPlot(BaseScalingPlot):
    """Scaling plot with number of nodes on the x-axis."""

    name = "node_scaling_plot"
    x_variable = "num_nodes"
    x_label = "Number of Nodes"
    x_short = "#nodes"
    required_variables = [
        "local_num_threads",
        "tasks_per_node",
        "num_nodes",
        "model_time_sim",
        "time_simulate",
        "py_time_create",
        "py_time_connect",
        "time_update",
        "time_collocate_spike_data",
        "time_communicate_spike_data",
        "time_deliver_spike_data",
        "time_omp_synchronization_simulation",
        "time_mpi_synchronization",
    ]


SCALING_PLOT_CLASSES: tuple[type[BaseScalingPlot], ...] = (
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
