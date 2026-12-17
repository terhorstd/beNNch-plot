"Shared test fixtures."

import os

import pytest

os.environ.setdefault("MPLBACKEND", "Agg")
# rich-click forces colored output if one of these is set (GitHub Actions sets
# GITHUB_ACTIONS); it reads them on import, so they are removed before any test
# module imports the command line. Tests compare plain text.
for _variable in ("FORCE_COLOR", "PY_COLORS", "GITHUB_ACTIONS"):
    os.environ.pop(_variable, None)


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Run each test in an empty directory with its own XDG config home."""
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.delenv("BENNCH_PLOT_VIEWS_PATH", raising=False)
    return workdir


PLOT_FILE = '''
from bennch.plot.view.definition import PlotDefinition


class {cls}(PlotDefinition):
    """{doc}"""
'''


@pytest.fixture
def write_plot():
    """Return a helper writing a minimal plot definition file (one class)."""

    def write(path, cls="MyPlot", doc="A test plot."):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(PLOT_FILE.format(cls=cls, doc=doc))
        return path

    return write
