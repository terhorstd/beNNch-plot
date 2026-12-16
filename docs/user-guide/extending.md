# Extending beNNch-plot

## Writing own extractors

In addition to shell-based `parser` definitions (see {doc}`/user-guide/creating-a-plot`), extractors can be
implemented in Python.
Extractors can be used from different variable definitions.
The only requirement is that they can be loaded with the normal Python `import` mechanism.

* The `bennch.extractors` package is meant to define default extractors that are available with every installation
  of beNNch.
* Users can create their own Python packages, or install group-shared extractors into the Python environment.
  These can be loaded by the same mechanism.
* Each study may define its own extractors by adding Python files directly to the current directory, which makes
  them importable with normal Python mechanics.

:::{note}
How to configure Python extractors in `config.yaml` is not yet documented.
Currently, only the shell-based `parser` extractor is implemented in the package, see
{doc}`/user-guide/creating-a-plot`.
:::

## Writing own plot definitions

A plot definition is a Python class derived from `bennch.plot.view.definition.PlotDefinition` with a `name`.
`bennch-plot view save <name>` fetches the variables the definition asks for, for all runs of the current set,
creates a figure and passes its axes to the `render()` method, which draws the plot.
Afterwards the set ID is printed along the right edge, the plot metadata is attached and the figure is saved.

### Where plot definitions are found

Plots are looked up by name in three layers. The first layer that defines the name wins:

1. **local**: Python files in the current directory (`./*.py`) and in `./plots/*.py`, in that order.
   `bennch-plot view --plots-dir DIR ...` uses `DIR` instead (repeatable).
2. **repository**: a directory shared across projects, configured per user in
   `$XDG_CONFIG_HOME/bennch-plot/config.yaml` (usually `~/.config/bennch-plot/config.yaml`):

   ```yaml
   views:
     repository: ~/lab/bennch-plots
   ```

   The environment variable `BENNCH_PLOT_VIEWS_REPOSITORY` overrides this setting.
3. **builtin**: the plots shipped in `bennch.plot.builtins`: `thread-scaling`, `task-scaling`, `node-scaling` and
   `simple`.

`bennch-plot view list` shows all plots with their layer and source file; `--all` also shows plots hidden by a plot
of the same name in an earlier layer. A local file can therefore replace a built-in plot by using its name.

Only files that import from `bennch.plot` and define a class are imported, other scripts in the study directory are
never executed. Files whose name starts with `_` are skipped. Files are imported in isolation: they cannot import
sibling files from the same directory, so put shared helpers into an installed package.

:::{warning}
Loading a plot definition executes its Python code. Only configure repositories you trust.
:::

### Writing a plot definition

```python
# plots/sim_time.py
from bennch.plot.view.definition import PlotDefinition
from bennch.plot.view.options import PlotOption


class SimulationTime(PlotDefinition):
    """Simulation time per run."""

    name = "sim-time"  # must be a string literal
    required_variables = ["num_nodes", "time_simulate"]

    def __init__(self, marker: str = "o"):
        self.marker = marker

    @classmethod
    def options(cls):
        return [PlotOption(name="marker", default="o", help="Matplotlib marker.")]

    def render(self, ax, values):
        runs = sorted(values.values(), key=lambda run: run["num_nodes"])
        ax.plot([r["num_nodes"] for r in runs], [r["time_simulate"] for r in runs], marker=self.marker)
        ax.set_xlabel("Number of nodes")
        ax.set_ylabel("Simulation time [s]")
        return {}  # no additional metadata
```

```shell
bennch-plot view save sim-time --help
bennch-plot view save --type svg sim-time --marker x
```

The parts of a definition:

| Member | Purpose |
| --- | --- |
| `name` | Name used on the command line. Must be a string literal, so it can be found without importing every file. |
| `summary` or docstring | One-line description shown by `view list`. |
| `options()` | Plot-specific options as a list of `PlotOption`, see below. Their values are passed to `__init__` as keyword arguments. |
| `required_variables` | Variables (keys of `vars` in `config.yaml`) fetched for every run. |
| `optional_variables` | Subset of the required variables that may be missing (value `None`). |
| `render(ax, values)` | Draws into the given matplotlib axes. Plots with several panels may split them, e.g. with `ax.get_subplotspec().subgridspec(...)`. Returns a dict of additional metadata fields (may be empty). It must not create or save a figure itself. |
| `figsize` | Figure size in inches, default `(6.4, 4.8)`. |
| `stem` | Default output file name without extension; empty means `name` with `_` instead of `-` (`sim_time` above). |

`PlotOption` describes an option independently of the command line library:

| Field | Meaning |
| --- | --- |
| `name` | Keyword argument of `__init__` (not a Python keyword, not `help`). On the command line it is `--name` with `_` replaced by `-` (`x_label` → `--x-label`). |
| `help` | One-line description shown by `--help`. |
| `type` | `str` (default), `int`, `float` or `bool`. A `bool` option is a flag pair `--name/--no-name`. |
| `choices` | Tuple of allowed values of a `str` option. |
| `default` | Value of type `type` if the option is not given (default `None`; `False` for `bool`). |
| `required` | The option must be given; cannot be combined with `default` or `type=bool`. |

Inconsistent declarations, e.g. a default that is not one of the choices, fail when the plot is loaded.

The axis scale options are ready-made: `XSCALE` and `YSCALE` (`--xscale`/`--yscale`, `linear` or `log`, default
`linear`) from `bennch.plot.view.options`. Use `XSCALE.with_default("log")` for another default.

A definition can also extend a built-in one, e.g. `class Mine(ThreadScalingPlot)` with its own `name`.
