"Tests for plot identity: class-derived names, option values, keys (ADR 0002)."

from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from scaling_data import thread_scaling_values

from bennch.plot.builtins.scaling import ScalingPlot, ThreadScalingPlot
from bennch.plot.io.classes.files import source_digest
from bennch.plot.models import UuidSet
from bennch.plot.plotter import Plotter
from bennch.plot.view.definition import PlotDefinition, command_name_of
from bennch.plot.view.sources import PlotSourceManager


@pytest.mark.parametrize(
    "class_name, expected",
    [
        ("ThreadScalingPlot", "thread-scaling"),
        ("SimplePlot", "simple"),
        ("Plot", "plot"),
        ("HPCBenchmarkPlot", "hpc-benchmark"),
        ("My_Fancy_Plot", "my-fancy"),
        ("Scaling2DPlot", "scaling2-d"),
    ],
)
def test_command_name_of(class_name, expected):
    """Kebab-case of the class name without a trailing ``Plot``."""
    assert command_name_of(class_name) == expected


def test_abstract_marker_is_not_inherited():
    """``abstract=True`` marks only the class whose statement carries it."""
    assert PlotDefinition.abstract and ScalingPlot.abstract
    assert not ThreadScalingPlot.abstract


def test_option_values_include_defaults_and_positionals():
    """The arguments of ``__init__`` are recorded by name, with defaults."""
    assert ThreadScalingPlot("linear").option_values == {"xscale": "linear", "yscale": "log"}


def render_meta(definition):
    """Render ``definition`` with synthetic data and return its metadata."""
    values = thread_scaling_values()
    rendered = Plotter().render(definition, values, UuidSet(frozenset(values)).key)
    plt.close(rendered.figure)
    return rendered.metadata


def test_key_changes_with_options():
    """Same definition and options give the same key, others another."""
    first, again = render_meta(ThreadScalingPlot()), render_meta(ThreadScalingPlot())
    other = render_meta(ThreadScalingPlot(xscale="linear"))
    assert first.key == again.key != other.key
    assert first.source_digest == other.source_digest


def test_local_override_is_visible_in_metadata():
    """A local ThreadScalingPlot replaces the builtin, recorded as local."""
    Path("plots").mkdir()
    Path("plots/mine.py").write_text(
        "from bennch.plot.builtins import scaling\n\n"
        "class ThreadScalingPlot(scaling.ThreadScalingPlot):\n    'My thread scaling.'\n"
    )
    entry = PlotSourceManager().resolver().find("thread-scaling")
    assert entry.source == "plots" and entry.cls is not None
    local, builtin = render_meta(entry.cls()), render_meta(ThreadScalingPlot())
    assert local.plot == builtin.plot == "thread-scaling"
    assert local.definition == "plots/mine.py:ThreadScalingPlot"  # as configured, not cwd-relative
    assert builtin.definition == "bennch.plot.builtins.scaling.ThreadScalingPlot"
    assert local.source_digest != builtin.source_digest and local.key != builtin.key


def test_reserved_metadata_fields_are_rejected():
    """render() must not return fields that the metadata sets itself."""

    class KeyPlot(ThreadScalingPlot):  # pylint: disable=too-few-public-methods
        """Returns a reserved field."""

        def render(self, ax, values):
            return {"key": "mine"}

    with pytest.raises(ValueError, match="reserved metadata fields"):
        render_meta(KeyPlot())
    assert not plt.get_fignums()


def test_source_digest_follows_file_edits():
    """Editing the defining file changes the digest of a loaded class."""
    Path("edit.py").write_text(
        "from bennch.plot.view.definition import PlotDefinition\n\nclass EditPlot(PlotDefinition):\n    pass\n"
    )
    cls = PlotSourceManager().resolver().find("edit").cls
    assert cls is not None
    before = source_digest(cls)
    Path("edit.py").write_text(Path("edit.py").read_text() + "# changed\n")
    assert source_digest(cls) != before
