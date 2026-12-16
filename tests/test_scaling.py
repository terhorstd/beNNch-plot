"Tests for the built-in scaling plots."

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from matplotlib.text import Text
from PIL import Image
from scaling_data import thread_scaling_values

from bennch.plot.builtins.scaling import (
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
    """render() produces the same bennch-meta as the former plot() did."""
    values = thread_scaling_values(detailed)
    rendered = Plotter().render(ThreadScalingPlot("log", "log"), values, UuidSet(frozenset(values)).key)
    plt.close(rendered.figure)
    expected = json.loads((DATA / golden).read_text())
    expected["plot"] = "thread-scaling"  # was the file stem before plots had names
    for row in expected["data"].values():
        del row["threads_per_task"]  # fetched before, but drawn by no panel
    assert json.loads(rendered.metadata.model_dump_json()) == expected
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
    assert cls.name == cls.stem.replace("_plot", "").replace("_", "-")
    plot = cls()
    assert (plot.x_scale, plot.y_scale) == ("log", "log")
    assert {opt.name: opt.default for opt in cls.options()} == {"x_scale": "log", "y_scale": "log"}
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
    assert labels == ["Wall time [s]", "Real-time factor", "Relative wall time [%]"]
