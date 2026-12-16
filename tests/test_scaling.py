"Tests for the built-in scaling plots."

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from matplotlib.text import Text
from PIL import Image
from scaling_data import thread_scaling_values

from bennch.plot.builtins.scaling import (
    MODEL_Y_LIMITS,
    DocsScalingPlot,
    NodeScalingPlot,
    PhaseFractionsPanel,
    RealTimeFactorPanel,
    RuntimePanel,
    TaskScalingPlot,
    ThreadScalingPlot,
    detect_scaling_plot,
)
from bennch.plot.models import UuidSet
from bennch.plot.plotter import Plotter

DATA = Path(__file__).parent / "data"


@pytest.mark.parametrize(
    "detailed, golden", [(True, "thread_scaling_meta.json"), (False, "thread_scaling_meta_no_timers.json")]
)
def test_render_metadata_matches_previous_plot(detailed, golden):
    """render() keeps the former bennch-meta and adds spread and factor."""
    values = thread_scaling_values(detailed)
    rendered = Plotter().render(ThreadScalingPlot("log", "log"), values, UuidSet(frozenset(values)).key)
    plt.close(rendered.figure)
    expected = json.loads((DATA / golden).read_text())
    expected["plot"] = "thread-scaling"  # was the file stem before plots had names
    for row in expected["data"].values():
        del row["threads_per_task"]  # fetched before, but drawn by no panel
    actual = json.loads(rendered.metadata.model_dump_json())
    actual_data, expected_data = actual.pop("data"), expected.pop("data")
    new_fields = {
        f: actual.pop(f) for f in ("version", "definition", "source_digest", "options", "distribution", "key")
    }
    assert new_fields["version"] == "2.0" and expected.pop("version") == "1.0"
    assert new_fields["definition"] == "bennch.plot.builtins.scaling.ThreadScalingPlot"
    assert new_fields["options"] == {"xscale": "log", "yscale": "log"}
    assert new_fields["distribution"].startswith("bennch.plot==")
    assert actual == expected
    assert actual_data.keys() == expected_data.keys()
    for x_value, row in expected_data.items():
        assert {k: actual_data[x_value][k] for k in row} == row  # former fields unchanged
        assert {"time_simulate_std", "construction_time_std", "sim_factor", "sim_factor_std"} <= actual_data[
            x_value
        ].keys()
    assert rendered.default_stem == "thread_scaling_plot"


@pytest.mark.parametrize(
    "varying, expected",
    [("local_num_threads", ThreadScalingPlot), ("tasks_per_node", TaskScalingPlot), ("num_nodes", NodeScalingPlot)],
)
def test_detect_scaling_plot(varying, expected):
    """detect_scaling_plot (deprecated alias) picks the varying axis."""
    probe = {i: {"local_num_threads": 1, "tasks_per_node": 1, "num_nodes": 1, varying: i + 1} for i in range(2)}
    assert detect_scaling_plot(probe) is expected


@pytest.mark.parametrize("cls", [ThreadScalingPlot, TaskScalingPlot, NodeScalingPlot])
def test_scaling_plots_are_named_with_log_defaults(cls):
    """Each scaling plot has a name and --xscale/--yscale defaulting to log."""
    assert cls.command_name() == cls.stem.replace("_plot", "").replace("_", "-")
    plot = cls()
    assert (plot.x_scale, plot.y_scale) == ("log", "log")
    assert {opt.name: opt.default for opt in cls.options()} == {"xscale": "log", "yscale": "log"}
    assert cls.optional_variables  # detailed timers may be missing


def test_deprecated_plot_writes_png():
    """The old plot() API warns and still writes <stem>.png with metadata."""
    values = thread_scaling_values()
    with pytest.warns(FutureWarning):
        fig = ThreadScalingPlot("log", "log").plot(values, UuidSet(frozenset(values)).key)
    plt.close(fig)
    assert "bennch-meta" in Image.open("thread_scaling_plot.png").info


def test_set_id_text_without_prefix():
    """The figure shows the bare set ID, without a "SetID:" prefix."""
    values = thread_scaling_values()
    set_id = UuidSet(frozenset(values)).key
    rendered = Plotter().render(ThreadScalingPlot(), values, set_id)
    texts = [t.get_text() for t in rendered.figure.findobj(Text)]
    plt.close(rendered.figure)
    assert set_id in texts
    assert not any("SetID" in t for t in texts)


def test_render_rejects_foreign_set_id():
    """The values must belong to the given set."""
    with pytest.raises(ValueError, match="values belong to set"):
        Plotter().render(ThreadScalingPlot(), thread_scaling_values(), "0" * 32)
    assert not plt.get_fignums()


@pytest.mark.parametrize("cls", [ThreadScalingPlot, TaskScalingPlot, NodeScalingPlot])
def test_required_variables_from_x_variable_and_panels(cls):
    """Each scaling plot fetches its x variable and the panel variables."""
    variables = cls().required_variables
    assert variables[0] == cls.x_variable  # e.g. tasks_per_node for task-scaling
    for panel in (RuntimePanel, RealTimeFactorPanel, PhaseFractionsPanel):
        assert set(panel.required_variables) <= set(variables)
    assert len(variables) == len(set(variables))
    assert cls().optional_variables == PhaseFractionsPanel.required_variables


def test_panels_draw_into_given_axes():
    """ScalingPlot hands one axes to each panel (3 with detailed timers)."""
    values = thread_scaling_values()
    rendered = Plotter().render(ThreadScalingPlot(), values, UuidSet(frozenset(values)).key)
    labels = [ax.get_ylabel() for ax in rendered.figure.axes]  # pylint: disable=not-an-iterable
    plt.close(rendered.figure)
    assert labels == [
        r"$T_{\mathrm{wall}}$ [s] for $T_{\mathrm{model}} = 0.001$ s",
        r"Real-time factor $T_{\mathrm{wall}}/T_{\mathrm{model}}$",
        "Relative wall time [%]",
    ]


def test_real_time_factor_uses_model_time_in_ms():
    """model_time_sim is in ms: 1 s model and 10 s wall time give 10."""
    values = thread_scaling_values()
    for run in values.values():
        run.update(model_time_sim=1000.0, time_simulate=10.0)
    rendered = Plotter().render(ThreadScalingPlot(), values, UuidSet(frozenset(values)).key)
    plt.close(rendered.figure)
    row = rendered.metadata.model_dump()["data"][1]
    assert (row["sim_factor"], row["sim_factor_std"]) == (10.0, 0.0)


def test_spread_over_repetitions():
    """Each x value aggregates 2 runs: mean plus sample standard deviation."""
    data = ThreadScalingPlot().aggregate(thread_scaling_values())
    assert data[1]["py_time_create"] == 1.5 and data[1]["py_time_create_std"] == pytest.approx(0.5**0.5)


def test_docs_scaling_two_panels_with_model_limits():
    """docs-scaling: 2 panels, linear axes, fixed y limits per model."""
    assert issubclass(DocsScalingPlot, NodeScalingPlot) and DocsScalingPlot.command_name() == "docs-scaling"
    assert {o.name: o.default for o in DocsScalingPlot.options()} == {
        "xscale": "linear",
        "yscale": "linear",
        "model": None,
    }
    assert not DocsScalingPlot().optional_variables
    assert not set(PhaseFractionsPanel.required_variables) & set(DocsScalingPlot().required_variables)
    values = thread_scaling_values()
    for index, run in enumerate(values.values()):
        run["num_nodes"] = 2 ** (index // 2)
    rendered = Plotter().render(DocsScalingPlot(model="microcircuit"), values, UuidSet(frozenset(values)).key)
    axes = list(rendered.figure.axes)  # pylint: disable=not-an-iterable
    plt.close(rendered.figure)
    assert len(axes) == 2
    assert [ax.get_ylim()[1] for ax in axes] == list(MODEL_Y_LIMITS["microcircuit"])
    assert [ax.xaxis.get_scale() for ax in axes] == ["linear", "linear"]
    with pytest.raises(ValueError, match="model must be one of"):
        DocsScalingPlot(model="brunel")
