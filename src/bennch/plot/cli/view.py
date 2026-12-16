"The ``bennch-plot view`` command group: list and save named plot definitions."

from pathlib import Path
from typing import Any

import rich_click as click
from rich.table import Table

from bennch.plot.io.classes import LAYERS, PlotEntry, PlotLoadError, PlotNotFoundError, PlotResolver, default_resolver
from bennch.plot.io.config import load_user_config, user_config_path
from bennch.plot.plotter import SUPPORTED_TYPES, OutputTypeError, Plotter
from bennch.plot.view.options import PlotOption

PLOTS_DIRS_KEY = "bennch.plot.view.plots_dirs"
RESOLVER_KEY = "bennch.plot.view.resolver"


def get_resolver(ctx: click.Context) -> PlotResolver:
    "Return the resolver of this invocation, created on first use."
    if RESOLVER_KEY not in ctx.meta:
        ctx.meta[RESOLVER_KEY] = default_resolver(ctx.meta.get(PLOTS_DIRS_KEY))
    return ctx.meta[RESOLVER_KEY]


@click.group(name="view")
@click.option(
    "--plots-dir",
    "plots_dirs",
    multiple=True,
    type=click.Path(file_okay=False, exists=True, path_type=Path),
    help="Look for local plot files here instead of ./ and ./plots (repeatable).",
)
@click.pass_context
def cli_view(ctx: click.Context, plots_dirs: tuple[Path, ...]):
    """
    List and save named plots.

    Plots are looked up by name in three layers, the first match wins:
    local files (./*.py, ./plots/*.py), the repository configured as
    `views.repository` in the user config or by $BENNCH_PLOT_VIEWS_REPOSITORY,
    and the built-in plots.
    """
    ctx.meta[PLOTS_DIRS_KEY] = list(plots_dirs) or None


def _row_style(entry: PlotEntry) -> str:
    "Rich style of a listing row."
    if entry.error:
        return "red"
    return "dim" if entry.shadowed_by else ""


@cli_view.command(name="list")
@click.option("--layer", type=click.Choice(LAYERS), help="Only show plots of this layer.")
@click.option("--all", "show_all", is_flag=True, help="Also show shadowed plots.")
@click.option("--flat", is_flag=True, help="Print the names only, one per line.")
@click.pass_context
def cli_view_list(ctx: click.Context, layer: str | None, show_all: bool, flat: bool) -> Table | str:
    """
    List the available plots.

    Files that fail to load are always listed (in red). Plots shadowed by a
    plot of the same name in an earlier layer are only listed with --all.
    """
    entries = [
        e
        for e in get_resolver(ctx).entries()
        if (layer is None or e.layer == layer) and (show_all or e.error or not e.shadowed_by)
    ]
    if flat:
        return "\n".join(e.name for e in entries if e.cls is not None and not e.shadowed_by)
    repository = load_user_config().views.repository
    table = Table(title=f"repository: {repository or f'(not set, see {user_config_path()})'}")
    for column in ("NAME", "LAYER", "SOURCE", "SUMMARY"):
        table.add_column(column)
    for entry in entries:
        summary = f"shadowed by {entry.shadowed_by}" if entry.shadowed_by else entry.summary
        table.add_row(entry.name, entry.layer, entry.origin, summary, style=_row_style(entry))
    return table


def click_option(option: PlotOption) -> click.Option:
    "Return the command line option for a plot option."
    if option.type is bool:
        negated = "--no-" + option.flag.removeprefix("--")
        return click.Option(
            [f"{option.flag}/{negated}", option.name],
            default=bool(option.default),
            show_default=True,
            help=option.help,
        )
    # click treats an explicit default=None as a value: pass only if set
    default = {} if option.default is None else {"default": option.default, "show_default": True}
    return click.Option(
        [option.flag, option.name],
        type=click.Choice(option.choices) if option.choices else option.type,
        required=option.required,
        help=option.help,
        **default,
    )


class PlotSaveGroup(click.RichGroup):
    """Group whose subcommands are the plot definitions found by name."""

    def list_commands(self, ctx: click.Context) -> list[str]:
        "Return the known plot names without importing user files."
        return get_resolver(ctx).names()

    def resolve_command(self, ctx: click.Context, args: list[str]):
        "Fail with a helpful message if the plot is unknown or broken."
        if args and not args[0].startswith("-"):
            try:
                get_resolver(ctx).find(args[0])
            except PlotNotFoundError:
                known = ", ".join(self.list_commands(ctx)) or "(none)"
                ctx.fail(f"No plot named {args[0]!r}. Known plots: {known}")
            except PlotLoadError as exc:
                ctx.fail(f"Cannot load plot {args[0]!r}: {exc}")
        return super().resolve_command(ctx, args)

    def get_command(self, ctx: click.Context, cmd_name: str) -> click.Command | None:
        "Build the command of the plot called ``cmd_name``, None if unknown."
        try:
            entry = get_resolver(ctx).find(cmd_name)
        except (PlotNotFoundError, PlotLoadError):
            return None
        assert entry.cls is not None
        definition_cls = entry.cls

        def save_plot(ctx: click.Context, **options: Any) -> str:
            plotter = ctx.find_object(Plotter)
            if plotter is None:
                raise RuntimeError("plot command used outside of `view save`")
            return str(plotter.plot(definition_cls(**options)))

        return click.RichCommand(
            name=cmd_name,
            params=[click_option(option) for option in definition_cls.options()],
            callback=click.pass_context(save_plot),
            help=f"{definition_cls.__doc__ or ''}\n\nLoaded from {entry.layer}: {entry.origin}",
        )


@cli_view.group(name="save", cls=PlotSaveGroup, subcommand_metavar="NAME [PLOT OPTIONS]...")
@click.option(
    "--type",
    "-t",
    "file_type",
    type=click.Choice(SUPPORTED_TYPES),
    help="File type [default: from --output suffix, else png].",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Output file [default: <plot stem>.<type>].",
)
@click.option("--dpi", type=int, default=300, show_default=True, help="Resolution of raster formats.")
@click.pass_context
def cli_view_save(ctx: click.Context, file_type: str | None, output: Path | None, dpi: int):
    """
    Render the plot NAME for the current set and save it.

    Plot-specific options follow the name, see
    `bennch-plot view save NAME --help`.
    """
    try:
        ctx.obj = Plotter(file_type, output, dpi)
    except OutputTypeError as exc:
        raise click.UsageError(str(exc), ctx) from exc
