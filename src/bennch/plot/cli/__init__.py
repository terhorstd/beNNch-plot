#!/usr/bin/env python
"Translated script to be integrated, received by mail."

import logging
import sys
import warnings
from functools import update_wrapper
from io import TextIOWrapper
from itertools import product
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import rich_click as click
from rich.progress import track

from bennch.plot.builtins.scaling import SCALING_PLOT_CLASSES, detect_scaling_plot
from bennch.plot.cli.view import cli_view
from bennch.plot.io import save_model
from bennch.plot.io.cache import Cache, SetCache, cache_key
from bennch.plot.io.config import load_config
from bennch.plot.io.config.models import Config
from bennch.plot.io.state import DEFAULT_STATE_FILENAME, load_state
from bennch.plot.io.state.models import State
from bennch.plot.io.tarball import get_variable_value, get_variables, list_files
from bennch.plot.io.tarball.models import ValueCacheKey
from bennch.plot.io.uuids import export_uuid_set, import_uuid_set, import_uuids
from bennch.plot.models import UuidSet
from bennch.plot.plotter import Plotter
from bennch.plot.view import rich_view
from bennch.plot.view.doc_plot import ScalingPlot
from bennch.plot.view.models import ModelType

# import matplotlib.transforms as mtransforms

logging.basicConfig(level=logging.WARNING)
log = logging.getLogger(__name__)

STATE_KEY = "bennch.plot.state"


def pass_state(func):
    """
    Pass the project state as first argument, loading it on first use.

    The state is loaded from ``./state.yaml`` only for commands that change
    it and saved back only if the command finishes without an exception.
    """

    @click.pass_context
    def new_func(ctx, *args, **kwargs):
        root = ctx.find_root()
        if STATE_KEY not in root.meta:
            root.meta[STATE_KEY] = load_state()
        result = ctx.invoke(func, root.meta[STATE_KEY], *args, **kwargs)
        save_model(root.meta[STATE_KEY], DEFAULT_STATE_FILENAME)
        return result

    return update_wrapper(new_func, func)


@click.group(result_callback=click.pass_context(rich_view))
@click.option("--debug", "-d", help="increase logging to DEBUG level for given module.", multiple=True)
def cli(debug: list[str] | None = None):
    "BeNNch-plot based plotting functions."
    if sys.stdout.isatty():
        log.setLevel(logging.INFO)
        logging.getLogger("bennch.plot.builtins").setLevel(logging.INFO)
    if debug is not None:
        for modulename in debug:
            log.info("increasing debugging level on %s", modulename)
            logging.getLogger(modulename).setLevel(logging.DEBUG)


cli.add_command(cli_view)


@cli.group(name="get")
def cli_get():
    "Fetch specific metadata from given UUIDs."


@cli_get.command("variable")
@click.argument("uuid", type=UUID)
@click.argument("var_name")
def cli_get_var(uuid: UUID, var_name: str) -> None:
    "Get the variable value for the run with given UUID."
    config = load_config()
    return get_variable_value(uuid, config.vars[var_name], config.source)


@cli_get.command("variables")
@click.argument("var_names", nargs=-1, required=True)
def cli_get_vars(var_names: list[str]) -> dict[UUID, dict[str, Any]]:
    "Get the variable values for all runs in the current set."
    config = load_config()
    sets = SetCache()
    uset = sets.load(load_state().current_set.setid)

    if not all(var_name in config.vars for var_name in var_names):
        unknowns = [var_name for var_name in var_names if var_name not in config.vars]
        raise KeyError(f"Variable not known: {unknowns}")

    data: dict[UUID, dict[str, Any]] = {}
    for uuid, var_name in track(product(uset, var_names), total=len(uset) * len(var_names)):
        try:
            data.setdefault(uuid, {})[var_name] = get_variable_value(uuid, config.vars[var_name], config.source)
        except ValueError as exc:
            log.warning("could not extract %s from %s: %s", var_name, uuid, exc)
            data.setdefault(uuid, {})[var_name] = None  # debatable (!)
    return data


@cli_get.command("list")
@click.option("--flat", is_flag=True, help="return result as flat ascii output")
@click.argument("pattern", required=False)
@click.argument("uuid", required=False, type=UUID, nargs=-1)
def cli_get_list(flat: bool = False, pattern: str = "*", uuid: list[UUID] | None = None) -> dict[UUID, list[str]] | str:
    """
    Get a list of files available for the given UUID(s).

    If PATTERN is omitted '*' is implied. If no UUID is given then all UUIDs of
    the current set are queried.
    """
    config = load_config()
    if uuid:
        uset = UuidSet.model_validate(uuid)
    else:
        sets = SetCache()
        uset = sets.load(load_state().current_set.setid)
    log.debug("looking for files with pattern %s", pattern)
    log.debug("in list of uuids:\n    %s", "\n    ".join([str(u) for u in uset]))

    files: dict[UUID, list[str]] = {}
    for uid in uset:
        files[uid] = list_files(uid, pattern, config.source)
    if flat:
        return "\n".join("\n".join(lines) for lines in files.values())
    return files


@cli.group(name="set")
def cli_set():
    "Modify the currently active set of UUIDs."


@cli_set.command("reinit-cache")
def cli_set_init():
    "Initialize the cache directory."
    sets = SetCache()
    sets.reinit()
    log.debug("cache init done")


@cli_set.command(name="new")
@pass_state
def cli_set_new(state: State):
    "Set the current set of UUIDs to a new empty set."
    sets = SetCache()

    uset = UuidSet()

    sets.save(uset)
    state.current_set.setid = uset.key
    return state.current_set


@cli_set.command("add")
@click.argument("uuids", type=UUID, nargs=-1, required=True)
@pass_state
def cli_set_add(state: State, uuids: tuple[UUID, ...]):
    "Add the given UUID to the current set."
    sets = SetCache()

    uset = sets.load(state.current_set.setid)
    for uuid in uuids:
        uset = uset.add(uuid)

    sets.save(uset)
    state.current_set.setid = uset.key
    return state.current_set


@cli_set.command("rm")
@click.argument("uuid", type=UUID)
@pass_state
def cli_set_remove(state: State, uuid: UUID):
    "Remove the given UUID from the current set."
    sets = SetCache()

    uset = sets.load(state.current_set.setid)
    uset = uset.remove(uuid)

    sets.save(uset)
    state.current_set.setid = uset.key
    return state.current_set


@cli_set.command("select")
@click.argument("setid", type=str)
@pass_state
def cli_set_select(state: State, setid: str) -> str:
    "Select a known set."
    sets = SetCache()
    if setid in sets:
        state.current_set.setid = sets.load(setid).key
        assert state.current_set.setid == setid
        return setid
    candidates = sets.near_match(setid)
    if len(candidates) == 0:
        raise KeyError(f"No known set has setid='{setid}'")
    if len(candidates) > 1:
        raise KeyError(f"Multiple possible candidates for given setid pattern: {', '.join(candidates)}")
    setid = candidates[0]
    state.current_set.setid = sets.load(setid).key
    assert state.current_set.setid == setid
    return setid


@cli_set.command("like")
@click.argument("pattern", type=str)
def cli_set_like(pattern: str) -> str:
    """
    List sets with similar handles.

    This method may be used to implement tab-completion, or selection of
    approximate set names. Only valid set handles are returned. The returned
    list may be empty. The return value is newline separated to aid shell
    usage (e.g. for tab-completion).

    Does not change the *current set*.
    """
    return "\n".join(SetCache().near_match(pattern))


@cli_set.command(name="show")
@click.option(
    "--flat",
    is_flag=True,
    help="Dump the list as flat uuid-per-line string instead of the machine readable format.",
)
def cli_set_show(flat: bool = False):
    "Show the list of UUIDs in the current set."
    state = load_state()
    log.info("current set is %s", state.current_set)
    sets = SetCache()
    uset = sets.load(state.current_set.setid)
    if flat:
        return "\n".join([str(uuid) for uuid in uset])
    return uset


@cli_set.command(name="from")
@click.option("--overwrite", is_flag=True, help="Re-write the set to storage, even if it exists already.")
@click.argument("infile", type=click.File("r"))
@pass_state
def cli_set_from(state: State, infile: TextIOWrapper, overwrite: bool = False):
    """
    Read UUIDs from file or stdin and form a new set.

    INFILE is read as a text file and all matches of the regular expression
    for UUIDs are added to a new set; use `-` to read from stdin. Thus, the
    input does not need to be specially formatted. Note, that this also
    matches UUIDs in comments and other unexpected places.

    The new set is selected as the new *current set*.
    """
    log.debug("reading stdin...")
    sets = SetCache()
    uset = import_uuids(infile.read())
    sets.save(uset, overwrite)
    state.current_set.setid = uset.key
    return uset.key


@cli.command(name="testvalue")
@click.argument("uuid", type=click.UUID, default=uuid4())
@click.option("--overwrite", is_flag=True, help="Re-write the set to storage, even if it exists already.")
def cli_testvalue(uuid: UUID, overwrite=False):
    "Test the cache implementation by writing one entry and fetching it back."
    logging.getLogger("bennch.plot.io.cache").setLevel(logging.DEBUG)
    cache = Cache()
    key = cache_key(ValueCacheKey.model_validate({"uuid": uuid, "var": {"path": "foo.log", "parser": "cat"}}))
    write_data = {"text": "Hello world!", "answer": 42.0}
    cache.save(write_data, key=key, overwrite=overwrite)
    read_data = cache.load(key)
    assert read_data == write_data
    return read_data


@cli_set.command(name="import")
@click.option("--overwrite", is_flag=True, help="Re-write the set to storage, even if it exists already.")
@click.argument("setid", type=str)
@pass_state
def cli_set_import(state: State, setid: str, overwrite: bool = False):
    """Import a UUID set from the remote source."""
    text = import_uuid_set(setid, load_config().source)
    uset = import_uuids(text)

    if uset.key != setid:
        raise click.ClickException(f"Remote set {setid!r} contains UUIDs for set {uset.key!r}.")

    sets = SetCache()
    sets.save(uset, overwrite)
    state.current_set.setid = uset.key
    return uset.key


@cli_set.command(name="export")
def cli_set_export():
    """Save the current UUID set next to the remote UUID tarballs."""
    sets = SetCache()
    uset = sets.load(load_state().current_set.setid)

    export_uuid_set(uset, load_config().source)
    return "Set is exported to the cluster"


@cli_set.command(name="fsck")
def cli_set_fsck():
    "Run a consistency check on the local SetCache."
    sets = SetCache()
    return sets.fsck()


@cli.group(name="config")
def cli_config():
    "Group of configuration subcommands."


@cli_config.command("show")
def cli_config_show() -> Config:
    "Display loaded configuration."
    return load_config()


@cli.command(name="scaling")
@click.argument("csvfile", type=click.Path(dir_okay=False, exists=True, path_type=Path))
@click.option("--model", "-m", help="Style options for specific model.", type=click.Choice(ModelType), required=True)
@click.option("--output", "-o", type=click.Path(exists=False, path_type=Path))  # examples=[ 'hpc-v3.9-rc1.png']
def plot_docs(csvfile: Path, model: ModelType, output: Path) -> None:
    "Create a standard benchmark plot for the documentation."
    docplot = ScalingPlot()

    plt = docplot.plot(csvfile, model)

    show = False
    if output is None:
        log.warning("use --output to save as a file without opening a GUI.")
        output = csvfile.with_suffix(".png")
        show = True

    plt.savefig(output, dpi=400)
    log.info("saved as %s.", output)
    if show:
        plt.show()


@cli.command("scaling-auto")
@click.option("--xscale", type=click.Choice(["log", "linear"]), default="log", show_default=True, help="x-axis scale.")
@click.option("--yscale", type=click.Choice(["log", "linear"]), default="log", show_default=True, help="y-axis scale.")
def cli_auto_scaling_plot(xscale: str, yscale: str):
    """
    Detect thread, task or node scaling and plot it (deprecated).

    Use `bennch-plot view save thread-scaling` (or task-scaling,
    node-scaling) instead.
    """
    warnings.warn(
        "`bennch-plot scaling-auto` is deprecated, use `bennch-plot view save thread-scaling`, "
        "`task-scaling` or `node-scaling` instead.",
        FutureWarning,
        stacklevel=1,
    )
    config = load_config()
    uset = UuidSet(frozenset(SetCache().load(load_state().current_set.setid)))

    # 1. Fetch only the layout variables.
    probe_vars = [cls.x_variable for cls in SCALING_PLOT_CLASSES if cls.x_variable in config.vars]
    missing = [cls.x_variable for cls in SCALING_PLOT_CLASSES if cls.x_variable not in config.vars]
    if missing:
        log.warning("not in config.vars, cannot detect scaling over: %s", ", ".join(missing))
    log.info("Probing layout variables %s…", probe_vars)
    probe = get_variables(uset, probe_vars, config, optional=probe_vars)

    # 2. Decide which plot fits the data.
    plot = detect_scaling_plot(probe)(x_scale=xscale, y_scale=yscale)

    # 3. Fetch the remaining variables and merge.
    remaining = [v for v in plot.required_variables if v not in probe_vars]
    rest = get_variables(uset, remaining, config, optional=plot.detailed_timer_variables)
    values = {uuid: {**probe[uuid], **rest[uuid]} for uuid in uset}

    plotter = Plotter("png")
    plotter.save(plotter.render(plot, values, uset.key))
    return values
