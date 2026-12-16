"Tests for the `bennch-plot view` commands."

from pathlib import Path

import pytest
from click.testing import CliRunner
from PIL import Image
from scaling_data import thread_scaling_values

from bennch.plot import cli as cli_module
from bennch.plot import plotter
from bennch.plot.cli import cli
from bennch.plot.io.config.models import Config
from bennch.plot.models import UuidSet

VALUES = thread_scaling_values()
UUIDS = UuidSet(frozenset(VALUES))


def invoke(*args):
    """Run the CLI and return the result."""
    return CliRunner().invoke(cli, list(args), catch_exceptions=False)


@pytest.fixture
def fake_data(monkeypatch):
    """Serve the synthetic thread scaling set instead of remote data."""
    config = Config.model_validate(
        {
            "source": {"host": "h", "path": "p"},
            "vars": {v: {"path": "x", "parser": "cat"} for v in VALUES[next(iter(UUIDS))]},
        }
    )

    class FakeSetCache:  # pylint: disable=too-few-public-methods
        """SetCache returning the synthetic set."""

        def load(self, _setid):
            """Return the synthetic set for any set ID."""
            return UUIDS

    def fake_get_variables(uuids, names, _config, **_options):
        return {u: {n: VALUES[u][n] for n in names} for u in uuids}

    for module in (plotter, cli_module):
        monkeypatch.setattr(module, "load_config", lambda: config)
        monkeypatch.setattr(module, "SetCache", FakeSetCache)
        monkeypatch.setattr(module, "get_variables", fake_get_variables)


def test_list_without_project_config():
    """`view list` works without bennch.yaml and shows the builtins."""
    assert invoke("view", "list").exit_code == 0
    result = invoke("view", "list", "--source", "bennch.plot.builtins", "--flat")
    assert "thread-scaling" in result.output.split()
    assert not Path("bennch.yaml").exists()


def test_list_does_not_rewrite_project_config():
    """bennch.yaml stays byte-identical after `view list`/`sources`."""
    text = "version: '1.0'\nsource: {host: h, path: p}  # keep my formatting\n"
    Path("bennch.yaml").write_text(text)
    invoke("view", "list")
    invoke("view", "sources")
    assert Path("bennch.yaml").read_text() == text


def test_list_flat_and_shadowing(write_plot):
    """--flat prints winners only; --all shows shadowed entries."""
    write_plot(Path("plots/mine.py"), cls="ThreadScalingPlot", doc="My own scaling.")
    assert sorted(invoke("view", "list", "--flat").output.split()) == [
        "docs-scaling",
        "node-scaling",
        "simple",
        "task-scaling",
        "thread-scaling",
    ]
    result = invoke("view", "list", "--all")
    assert "plots/mine.py" in result.output.replace("│", "").replace(" ", "")  # undo wrapping


def test_save_help_shows_plot_options():
    """Plot options are documented per plot."""
    result = invoke("view", "save", "thread-scaling", "--help")
    assert result.exit_code == 0
    assert "--xscale" in result.output and "--yscale" in result.output


def test_save_unknown_plot():
    """Unknown names fail with the list of known plots."""
    result = CliRunner().invoke(cli, ["view", "save", "nope"])
    assert result.exit_code != 0
    output = " ".join(result.output.replace("│", " ").split())  # undo panel wrapping
    assert "Known plots: docs-scaling, node-scaling, task-scaling, thread-scaling, simple" in output


@pytest.mark.usefixtures("fake_data")
def test_save_png_with_defaults():
    """`view save --type png thread-scaling` writes a PNG with metadata."""
    result = invoke("view", "save", "--type", "png", "thread-scaling")
    assert result.exit_code == 0, result.output
    assert "bennch-meta" in Image.open("thread_scaling_plot.png").info


@pytest.mark.usefixtures("fake_data")
def test_save_type_from_output_suffix():
    """The type follows the --output suffix if --type is not given."""
    result = invoke("view", "save", "-o", "out.svg", "thread-scaling", "--xscale", "linear")
    assert result.exit_code == 0, result.output
    assert Path("out.svg").read_text().lstrip().startswith("<?xml")


@pytest.mark.usefixtures("fake_data")
def test_save_local_definition():
    """A user file in ./plots is usable by name."""
    Path("plots").mkdir()
    Path("plots/custom.py").write_text(
        "from bennch.plot.builtins.scaling import ThreadScalingPlot\n\n"
        "class Custom(ThreadScalingPlot):\n    'Custom scaling.'\n"
    )
    result = invoke("view", "save", "-o", "c.pdf", "custom")
    assert result.exit_code == 0, result.output
    assert Path("c.pdf").stat().st_size > 0


@pytest.mark.usefixtures("fake_data")
def test_deprecated_scaling_auto_alias():
    """The old command warns with FutureWarning and still writes the PNG."""
    with pytest.warns(FutureWarning, match="view save thread-scaling"):
        result = invoke("scaling-auto")
    assert result.exit_code == 0, result.output
    assert Path("thread_scaling_plot.png").exists()
    assert "(deprecated)" in invoke("--help").output  # listed, marked deprecated


@pytest.mark.parametrize(
    "args, message",
    [
        (["-o", "plot.jpg"], "unsupported output suffix .jpg"),
        (["-t", "pdf", "-o", "plot.png"], "does not match"),
    ],
)
def test_save_rejects_bad_type(args, message):
    """Contradicting or unsupported output types fail before fetching data."""
    result = CliRunner().invoke(cli, ["view", "save", *args, "thread-scaling"])
    assert result.exit_code != 0
    assert message in result.output


def test_save_broken_local_plot():
    """A broken local file shadowing a plot is reported, not skipped."""
    Path("bad.py").write_text(
        "from bennch.plot.view.definition import PlotDefinition\n"
        "raise RuntimeError('boom')\n"
        "class ThreadScalingPlot(PlotDefinition):\n    pass\n"
    )
    result = CliRunner().invoke(cli, ["view", "save", "thread-scaling"])
    assert result.exit_code != 0
    assert "Cannot load plot 'thread-scaling'" in result.output and "boom" in result.output


@pytest.mark.usefixtures("fake_data")
def test_save_simple():
    """The simple plot fetches exactly its two variables and saves them."""
    result = invoke(
        "view", "save", "simple", "--xvar", "local_num_threads", "--yvar", "time_simulate", "--yscale", "log"
    )
    assert result.exit_code == 0, result.output
    meta = Image.open("simple_local_num_threads_time_simulate.png").info["bennch-meta"]
    assert '"ylabel":"time_simulate"' in meta


def test_simple_requires_variables():
    """--xvar and --yvar are required."""
    result = CliRunner().invoke(cli, ["view", "save", "simple", "--xvar", "a"])
    assert result.exit_code != 0
    assert "--yvar" in result.output
