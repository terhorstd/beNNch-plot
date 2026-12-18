"Tests for plot options and their command line form."

import pytest
import rich_click as click
from click.testing import CliRunner
from pydantic import ValidationError

from bennch.plot.cli.view import click_option
from bennch.plot.view.options import XSCALE, PlotOption


@pytest.mark.parametrize(
    "fields, message",
    [
        ({"name": "x-scale"}, "Python identifier"),
        ({"name": "class"}, "Python identifier"),
        ({"name": "help"}, "Python identifier"),
        ({"name": "grid", "type": bool, "required": True}, "cannot be required"),
        ({"name": "n", "type": int, "default": "abc"}, "not of type int"),
        ({"name": "n", "type": int, "default": True}, "not of type int"),
        ({"name": "grid", "type": bool, "default": "no"}, "not of type bool"),
        ({"name": "x", "required": True, "default": "a"}, "cannot have a default"),
        ({"name": "x", "type": int, "choices": ("1",)}, "need type str"),
        ({"name": "x", "choices": ("a", "b"), "default": "c"}, "not one of"),
        ({"name": "x", "nargs": 2}, "Extra inputs"),
    ],
)
def test_invalid_options_are_rejected(fields, message):
    """Inconsistent option declarations fail when the plot declares them."""
    with pytest.raises(ValidationError, match=message):
        PlotOption(**fields)


def test_int_default_is_a_valid_float():
    """``PlotOption(type=float, default=1)`` is accepted."""
    assert PlotOption(name="alpha", type=float, default=1).default == 1


def test_with_default_validates():
    """Copies with another default are checked like new options."""
    assert XSCALE.with_default("log").default == "log" and XSCALE.default == "linear"
    with pytest.raises(ValidationError, match="not one of"):
        XSCALE.with_default("cubic")


def run(option: PlotOption, *args: str):
    """Parse ``args`` for ``option``; return the result and received values."""
    received: dict[str, object] = {}
    command = click.Command("plot", params=[click_option(option)], callback=received.update)
    return CliRunner().invoke(command, list(args)), received


def test_name_is_keyword_and_flag():
    """``x_label`` is passed as keyword ``x_label`` from ``--x-label``."""
    result, received = run(PlotOption(name="x_label"), "--x-label", "Nodes")
    assert result.exit_code == 0, result.output
    assert received == {"x_label": "Nodes"}


def test_typed_default_and_choices():
    """Values get ``type``; choices are enforced; defaults apply."""
    assert run(PlotOption(name="bins", type=int, default=10))[1] == {"bins": 10}
    assert run(PlotOption(name="bins", type=int), "--bins", "3")[1] == {"bins": 3}
    result, _ = run(PlotOption(name="scale", choices=("log", "linear")), "--scale", "cubic")
    assert result.exit_code != 0 and "cubic" in result.output


def test_required_option():
    """A required option missing on the command line is a usage error."""
    result, received = run(PlotOption(name="xvar", required=True))
    assert result.exit_code != 0 and "--xvar" in result.output
    assert not received


@pytest.mark.parametrize("args, expected", [((), True), (("--no-grid",), False), (("--grid",), True)])
def test_bool_option_is_a_flag_pair(args, expected):
    """``bool`` options become ``--name/--no-name``."""
    assert run(PlotOption(name="grid", type=bool, default=True), *args)[1] == {"grid": expected}
