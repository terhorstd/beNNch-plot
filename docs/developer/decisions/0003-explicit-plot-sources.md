# ADR 0003: Project file `bennch.yaml` with explicit, ordered plot sources

- **Status:** Accepted
- **Date:** 2026-12-16
- **Scope:** `bennch.plot.io.config`, `bennch.plot.io.classes`, `bennch-plot view`, `PlotKey`
- **Amends:** {doc}`0002-plot-identity-by-class` (its fixed three-layer model and the `<layer>:` prefix of
  `definition`)

## Context

A project directory currently has two files:

- `config.yaml`: where the benchmark data lives (`source`: host and path) and how variables are extracted from it
  (`vars`: path, parser and cast per variable). It is **read-only**: `bennch-plot` never writes it, and a test checks
  that it stays byte-identical, so the user's formatting and comments are safe.
- `state.yaml`: the working state (the current set), written by commands such as `set select`.

Plot definitions are looked up in three fixed layers (ADR 0002):

1. `local`: `./*.py` and `./plots/*.py` of the working directory, scanned implicitly; both directories form *one*
   layer,
2. `repository`: a single directory, `views.repository` in the per-user config
   (`$XDG_CONFIG_HOME/bennch-plot/config.yaml`) or an environment variable,
3. `builtin`: the modules of `bennch.plot.builtins`, loaded by `BuiltinSource(package=...)`.

This has limits:

- Two plots with the same name in `./` and `./plots/` are an error, since they share a layer; there is no way to
  state that one of them should win.
- Only one shared directory can be configured, and installed plot packages cannot be used at all, although the
  loader for packages (`BuiltinSource`) already exists.
- Which directories are imported depends on the working directory; the static scan is the only protection against
  executing unrelated scripts.
- Configuring plot sources needs a project file that commands can change (`view add-path`). With `config.yaml`
  read-only, that would be a third project file next to `config.yaml` and `state.yaml`; later project settings
  would face the same problem.

## Decision

1. **`bennch.yaml` replaces `config.yaml` as the project configuration.** It holds the former `config.yaml` content
   (`source`, `vars`), the plot sources (`views`) and a format version:

   ```yaml
   version: "1.0"
   source:
     host: jureca
     path: /p/data1/.../bennch-datadump/
   vars:
     time_simulate:
       path: 0*_bench/work/stdout
       parser: grep -i time_simulate | cut -f2
       cast: float
   views:                       # plot sources, first match wins
     - path: myplots/           # relative to the directory of bennch.yaml
     - path: ~/lab/bennch-plots
     - module: myplots          # an installed package
   ```

   Its data model is a pydantic model; `version` is written when the file is created, files with an unknown version
   are rejected with a clear error. Other top-level keys are reserved for later settings. `state.yaml` stays
   separate: it changes with every `set select` and is not configuration.
2. **Changing the configuration: round trip, explicit commands only.** The read-only rule of `config.yaml` is
   replaced by:
   - `bennch.yaml` is changed only by *setup-style* commands whose purpose is to change the configuration (e.g.
     `view add-path`, and later commands such as adding a variable). Commands that read, fetch or plot (`view list`,
     `view save`, `get ...`, `set ...`) never write it.
   - Changes are made in round-trip mode (ruamel.yaml): comments, key order, quoting and formatting of untouched
     parts are kept; only the changed entries differ.
   - Tests check both: reading commands leave the file byte-identical, setup commands change only their entries.
3. **Migration from `config.yaml`:**
   - Without `bennch.yaml`, `config.yaml` is still read, with a `FutureWarning` pointing to the migration command.
   - `bennch-plot config migrate` (a setup command) creates `bennch.yaml` from `config.yaml` in round-trip mode,
     keeping its comments, and adds `version`. It does not delete `config.yaml`.
   - If both files exist, `bennch.yaml` is used and a warning says that `config.yaml` is ignored.
   - Cached values stay valid: cache keys are computed from the `VarConfig` content (`ValueCacheKey`), not from
     the file it is read from.
4. **`views` is an ordered list of sources.** Each entry is one source, either a directory (`path:`) or an installed
   package (`module:`). The complete lookup order is:
   1. the sources of `bennch.yaml`, or, if it has none, the implicit default `path: .` followed by
      `path: plots` (two sources, so `./` wins over `./plots/`),
   2. the sources of the per-user config (`views:`, the same list format), or `BENNCH_PLOT_VIEWS_PATH` if set
      (directories separated by `os.pathsep`, like `PYTHONPATH`), which replaces them,
   3. `module: bennch.plot.builtins`, last, unless it is listed explicitly in step 1 or 2 (it is then used, and
      shown, only at that position).

   `bennch-plot view --plots-dir DIR` replaces the sources of step 1 for one invocation.
5. **Names are unique per source, not per layer.** The first source defining a name wins, later ones are shown as
   shadowed by `view list --all`. Two plots with the same name *within one source entry* stay an error (ADR 0002).
6. **Path sources** are scanned and imported as the local and repository layers before (static scan, isolated
   import). Relative paths are resolved against the directory of the file that lists them, `~` and environment
   variables are expanded.
7. **Module sources** are imported completely, like the builtins: all public submodules of the package, without
   the static scan, since installed code is trusted by installing it.
8. **Setup commands for the plot sources:**
   - `bennch-plot view sources`: the effective list in lookup order, with the file each entry comes from and, if it
     differs from the entry as written, the directory it resolves to;
   - `bennch-plot view add-path DIR [--last]`: prepend (or append) a path source; the directory must exist;
   - `bennch-plot view add-module MODULE [--last]`: prepend (or append) a module source; the module must be
     importable in the environment of `bennch-plot` (`importlib.util.find_spec`);
   - `bennch-plot view remove SOURCE`: remove a path or module source;
   - `--project` (default) changes `bennch.yaml`, `--user` the per-user config; there, relative paths are stored as
     absolute paths, since relative entries of the user config resolve against its directory.

   New sources are prepended by default, since adding a source is mostly done to override plots of the existing
   ones. They create the file (`bennch.yaml` with `version`) if it does not exist. The operations live in
   `bennch.plot.view.sources.PlotSourceManager`; the command line only parses arguments and presents results.
9. **References and keys:**
   - `definition` of a plot from a module source is its import path (`myplots.scaling.FancyPlot`); from a path
     source it is the source path as configured plus file and class (`myplots/mine.py:ThreadScalingPlot`). The
     `<layer>:` prefix of ADR 0002 is dropped.
   - `PlotKey` gets an optional `distribution` field: name and version of the installed distribution providing a
     module source (`importlib.metadata`), e.g. `myplots==1.2.0`, and `bennch-plot==…` for the builtins. It is
     empty for path sources, whose content is covered by `source_digest`.
10. **Per-user config without migration:** the former form `views: {repository: DIR}` and the variable for a single
    repository directory are dropped; a user config in the old form is rejected with an error naming the file.
    `views` as a list and `BENNCH_PLOT_VIEWS_PATH` replace them.

## Consequences

Positive:

- One versioned project file for all configuration; later settings get a home without a new file.
- Setup commands can change the configuration without destroying the user's comments and formatting.
- The precedence of all plot sources is explicit, visible (`view sources`) and editable; any number of sources is
  possible.
- A plot in `./` and one in `./plots/` no longer conflict; `./` wins by its position.
- Installed plot packages are supported; their plots carry an import path and a distribution version in the
  metadata, the strongest provenance for published plot collections.
- With registered sources nothing in the working directory is imported unless listed.

Negative:

- `bennch.yaml` is no longer guaranteed untouched: it changes whenever a setup command is run. Round-trip editing
  keeps comments and formatting, but rare YAML constructs (anchors, unusual indentation) may be normalized in the
  changed parts, and plain strings spanning several lines are refolded at 80 characters, also in unchanged
  entries (their values stay the same). Projects should keep it under version control.
- Projects, documentation (about ten pages mention `config.yaml`) and examples (`examples/doc-plots/config.yaml`)
  must be migrated; `config.yaml` is read with a warning during a transition period.
- Three places contribute plot sources (`bennch.yaml`, per-user config, environment); `view sources` must make the
  result obvious.
- The implicit default keeps executing qualifying files in `./` and `./plots/` of projects without plot sources.
- Plot references of path sources depend on how the path is written in the configuration (`myplots/` vs.
  `./myplots`); the content is still identified by `source_digest`.
- A module source must be installed in the same environment as `bennch-plot`; `add-module` checks this only when
  the source is added.
- `BENNCH_PLOT_VIEWS_PATH` needs custom parsing, since pydantic-settings expects JSON for list values.

## Alternatives considered

Keep `config.yaml` read-only and add `bennch.yaml` for the plot sources only
: Keeps the guarantee that the data configuration is never written, but splits the project configuration over two
  files and repeats the problem for every later setting that commands should change.

Store the plot sources in `state.yaml`
: Writable, but mixes configuration with the working state (current set).

Rewrite the configuration file from the data model (plain `model_dump`)
: Simple, but loses comments and formatting; not acceptable for a file users edit by hand.

Python entry points (`[project.entry-points."bennch.plot.views"]`)
: Installed packages would be found without registration, but implicitly and without a defined order between
  packages. `view sources` may later list such packages as suggestions.

Keep the fixed layers and treat `./` and `./plots/` as two layers
: Solves the immediate conflict only; no installed packages, no ordering, one shared directory.

Search `bennch.yaml` in parent directories (like `.git`)
: Convenient in subdirectories, but differs from `state.yaml`, which is read from the working directory. Can be
  added later for all project files together.
