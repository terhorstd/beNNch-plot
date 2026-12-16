"Tests for the Plotter."

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from PIL import Image

from bennch.plot.models import PlotMetadata, UuidSet
from bennch.plot.plotter import METADATA_KEY, OutputTypeError, Plotter
from bennch.plot.view.definition import RenderedPlot


@pytest.fixture(name="rendered")
def fixture_rendered():
    """Return a trivial rendered plot."""
    fig = plt.figure()
    uuids = UuidSet()
    meta = PlotMetadata(plot="test", setid=uuids.key, uuids=uuids)
    yield RenderedPlot(figure=fig, metadata=meta, default_stem="test")
    plt.close(fig)


@pytest.mark.parametrize(
    "file_type, output, expected",
    [(None, None, "png"), ("svg", None, "svg"), (None, Path("a.pdf"), "pdf"), ("pdf", Path("a.PDF"), "pdf")],
)
def test_file_type_resolution(file_type, output, expected):
    """--type wins, else the output suffix, else png."""
    assert Plotter(file_type, output).file_type == expected


@pytest.mark.parametrize(
    "file_type, output, message",
    [
        ("jpg", None, "unsupported file type"),
        (None, Path("a.jpg"), "unsupported output suffix"),
        ("pdf", Path("a.png"), "does not match"),
    ],
)
def test_invalid_file_types(file_type, output, message):
    """Unsupported or contradicting types fail on construction."""
    with pytest.raises(OutputTypeError, match=message):
        Plotter(file_type, output)


def test_png_embeds_metadata(rendered):
    """PNG files carry the plot metadata; the default stem is used."""
    path = Plotter(dpi=50).save(rendered)
    assert path == Path("test.png")
    assert json.loads(Image.open(path).info[METADATA_KEY])["plot"] == "test"


@pytest.mark.parametrize("file_type", ["svg", "pdf"])
def test_other_types_are_written(rendered, tmp_path, file_type):
    """Vector formats are written (without bennch-meta)."""
    path = Plotter(output=tmp_path / f"out.{file_type}").save(rendered)
    assert path.stat().st_size > 0
    if file_type == "svg":
        assert METADATA_KEY not in path.read_text()


def test_save_closes_figure(rendered):
    """The figure is closed after saving."""
    Plotter().save(rendered)
    assert not plt.fignum_exists(rendered.figure.number)
