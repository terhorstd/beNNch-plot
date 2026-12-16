"The ``bennch-plot view`` command group: list, save and configure named plots."

from pathlib import Path
from typing import Any

import rich_click as click
from rich.table import Table
from rich.text import Text

from bennch.plot.io.classes import ConfiguredSource, PlotEntry, PlotLoadError, PlotNotFoundError, PlotResolver
from bennch.plot.io.config.models import ModuleSource
from bennch.plot.plotter import SUPPORTED_TYPES, OutputTypeError, Plotter
from bennch.plot.view.options import PlotOption
from bennch.plot.view.sources import PlotSourceManager

MANAGER_KEY = "bennch.plot.view.sources"


def get_manager(ctx: click.Context) -> PlotSourceManager:
    "Return the plot source manager of this invocation."
    return ctx.meta.setdefault(MANAGER_KEY, PlotSourceManager())


def get_resolver(ctx: click.Context) -> PlotResolver:
    "Return the resolver of this invocation, created on first use."
    return get_manager(ctx).resolver()


@click.group(name="view")
@click.option(
    "--plots-dir",
    "plots_dirs",
    multiple=True,
    type=click.Path(file_okay=False, exists=True, path_type=Path),
    help="Look for plot files here instead of the project's plot sources (repeatable).",
)
@click.pass_context
def cli_view(ctx: click.Context, plots_dirs: tuple[Path, ...]):
    """
    List, save and configure named plots.

    Plots are looked up by name in an ordered list of sources, the first
    match wins: the `views` of bennch.yaml (default: ./ and ./plots), the
    `views` of the user config (or $BENNCH_PLOT_VIEWS_PATH), and the built-in
    plots. See `bennch-plot view sources`.
    """
    ctx.meta[MANAGER_KEY] = PlotSourceManager(plots_dirs)


def _row_style(entry: PlotEntry) -> str:
    "Rich style of a listing row."
    if entry.error:
        return "red"
    return "dim" if entry.shadowed_by else ""


@cli_view.command(name="list")
@click.option("--source", "source", help="Only show plots of this source (path or module as configured).")
@click.option("--all", "show_all", is_flag=True, help="Also show shadowed plots.")
@click.option("--flat", is_flag=True, help="Print the names only, one per line.")
@click.pass_context
def cli_view_list(ctx: click.Context, source: str | None, show_all: bool, flat: bool) -> Table | str:
    """
    List the available plots.

    Files that fail to load are always listed (in red). Plots shadowed by a
    plot of the same name in an earlier source are only listed with --all.
    """
    entries = [
        e
        for e in get_resolver(ctx).entries()
        if (source is None or e.source == source) and (show_all or e.error or not e.shadowed_by)
    ]
    if flat:
        return "\n".join(e.name for e in entries if e.cls is not None and not e.shadowed_by)
    table = Table()
    for column in ("NAME", "SOURCE", "ORIGIN", "SUMMARY"):
        table.add_column(column)
    for entry in entries:
        summary = f"shadowed by {entry.shadowed_by}" if entry.shadowed_by else entry.summary
        table.add_row(entry.name, entry.source, entry.origin, summary, style=_row_style(entry))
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
            help=f"{definition_cls.__doc__ or ''}\n\nLoaded from {entry.origin} (source {entry.source})",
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


def _source_cell(configured: ConfiguredSource) -> Text:
    """
    Return the source as written, paths with a trailing slash.

    The resolved directory follows if it differs (``~``, variables, paths
    relative to the user config).
    """
    if isinstance(configured.entry, ModuleSource):
        return Text(configured.label)
    label = configured.label if configured.label.endswith("/") else configured.label + "/"
    cell = Text(label)
    directory = configured.directory()
    if directory != Path(configured.label):
        cell.append(f" → {directory}", style="dim")
    return cell


def _home_as_tilde(text: str) -> str:
    "Write a path below the home directory as ``~/...``."
    home = str(Path.home())
    return "~" + text[len(home) :] if text == home or text.startswith(home + "/") else text


@cli_view.command(name="sources")
@click.pass_context
def cli_view_sources(ctx: click.Context) -> Table:
    """
    Show the plot sources in lookup order.

    Lists where each source is configured; missing configured directories
    are red.
    """
    table = Table()
    for column in ("#", "KIND", "SOURCE", "FROM"):
        table.add_column(column)
    for number, configured in enumerate(get_manager(ctx).sources(), 1):
        is_path = not isinstance(configured.entry, ModuleSource)
        missing = is_path and not configured.implicit and not configured.directory().is_dir()
        kind = "path" if is_path else "module"
        cell = _source_cell(configured)
        table.add_row(str(number), kind, cell, _home_as_tilde(configured.origin), style="red" if missing else "")
    return table


def _first_option(command):
    "Add the --first/--last option of the add-* commands."
    return click.option(
        "--first/--last",
        default=True,
        help="Add before the other sources (default, to override them) or after them.",
    )(command)


def _scope_option(command):
    "Add the --project/--user option of the commands changing the sources."
    return click.option(
        "--project/--user",
        "project",
        default=True,
        help="Change bennch.yaml (default) or the per-user config.",
    )(command)


@cli_view.command(name="add-path")
@click.argument("directory", type=click.Path(file_okay=False))
@_first_option
@_scope_option
@click.pass_context
def cli_view_add_path(ctx: click.Context, directory: str, first: bool, project: bool) -> str:
    """
    Add DIRECTORY to the plot sources.

    bennch.yaml stores the path as given (relative to bennch.yaml); the user
    config stores relative paths as absolute paths.
    """
    return f"added path {directory} to {get_manager(ctx).add_path(directory, first, user=not project)}"


@cli_view.command(name="add-module")
@click.argument("module")
@_first_option
@_scope_option
@click.pass_context
def cli_view_add_module(ctx: click.Context, module: str, first: bool, project: bool) -> str:
    """
    Add the installed package MODULE to the plot sources.

    The package must be importable in the environment of bennch-plot.
    """
    return f"added module {module} to {get_manager(ctx).add_module(module, first, user=not project)}"


@cli_view.command(name="remove")
@click.argument("source")
@_scope_option
@click.pass_context
def cli_view_remove(ctx: click.Context, source: str, project: bool) -> str:
    """Remove the path or module SOURCE from the plot sources."""
    return f"removed {source} from {get_manager(ctx).remove(source, user=not project)}"
