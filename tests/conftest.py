"Shared test fixtures."

import os

import pytest

os.environ.setdefault("MPLBACKEND", "Agg")


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Run each test in an empty directory with its own XDG config home."""
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.delenv("BENNCH_PLOT_VIEWS_REPOSITORY", raising=False)
    return workdir


PLOT_FILE = '''
from bennch.plot.view.definition import PlotDefinition


class {cls}(PlotDefinition):
    """{doc}"""

    name = "{name}"
'''


@pytest.fixture
def write_plot():
    """Return a helper writing a minimal plot definition file."""

    def write(path, name, cls="MyPlot", doc="A test plot."):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(PLOT_FILE.format(cls=cls, name=name, doc=doc))
        return path

    return write
