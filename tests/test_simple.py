"Tests for the built-in simple plot."

import matplotlib.pyplot as plt
from scaling_data import thread_scaling_values

from bennch.plot.builtins.simple import SimplePlot
from bennch.plot.models import UuidSet
from bennch.plot.plotter import Plotter


def test_simple_plot():
    """Required variables follow the options; axes use the given scales."""
    plot = SimplePlot(xvar="local_num_threads", yvar="time_simulate", yscale="log")
    assert plot.required_variables == ["local_num_threads", "time_simulate"]
    values = thread_scaling_values()
    rendered = Plotter().render(plot, values, UuidSet(frozenset(values)).key)
    ax = rendered.figure.axes[0]  # pylint: disable=unsubscriptable-object
    assert (ax.xaxis.get_scale(), ax.yaxis.get_scale()) == ("linear", "log")
    assert len(ax.get_lines()[0].get_xdata()) == len(values)
    plt.close(rendered.figure)
    assert rendered.default_stem == "simple_local_num_threads_time_simulate"


def test_simple_defaults_to_linear():
    """Both axis scales default to linear."""
    assert {o.name: o.default for o in SimplePlot.options() if o.name.endswith("scale")} == {
        "xscale": "linear",
        "yscale": "linear",
    }


def test_render_draws_into_given_axes():
    """render() draws into the passed axes and returns metadata fields."""
    fig, ax = plt.subplots()
    extra = SimplePlot(xvar="local_num_threads", yvar="time_simulate").render(ax, thread_scaling_values())
    assert fig.axes == [ax] and len(ax.lines) == 1
    assert extra == {"xlabel": "local_num_threads", "ylabel": "time_simulate"}
    plt.close(fig)
