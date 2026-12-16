# Concepts

Terms have time and again been the source of confusion.
In the context of beNNch in particular, the concepts of a "run", a "simulation", a (Slurm) "job" and a (GitLab)
"pipeline" were difficult to differentiate for newcomers.

Run
: Elementary unit of data; defined by the results of exactly *one* simulation bundled with results and metadata
  into a single file.
  To uniquely identify a run, bennch relies on [UUID]s.
  Exactly one UUID is assigned to a run when data is packed into the collected data file
  (see also: [UUIDs vs. Hashes vs. Names][ADR-UUIDs-Hashes], an {abbr}`ADR (Architecture Decision Record)`).
  Separating each simulation with its own UUID allows re-running single failed Slurm jobs, and re-using single
  data points from previous studies.
  The UUID is also called the *run UUID*.
  Example: `12d47b36-32f1-48b8-ac49-40005cdbec30`

Datadump
: All result files of runs are stored in a location agreed upon by the research group.
  This may be a simple directory on a shared filesystem, or a managed git-annex type repository, etc.
  This is a temporary concept and may be replaced by other concepts of data repositories or databases.
  Currently the shared folder with all `<UUID>.tar.gz` files is conventionally called `bennch-datadump`.
  The location is configured in the `source` section of `bennch.yaml`, see {doc}`/remote-setup`.

Set
: A *set* (or *UUID set*) defines multiple runs to be used for an analysis, for example to extract data for
  scaling plots.
  A set is uniquely identifiable by a *hash*, its *set ID* (`setid`): a 32-character hexadecimal checksum
  computed from the set's contents.
  A set is unsorted (sorting is decided by the analysis, see below).
  For a given set of runs, the hash is always the same.
  Adding or removing a run therefore changes the set ID.
  The *current set* determines which runs are used to generate a plot.
  (ADR: [UUID sets][ADR-UUID-Sets]).
  See {doc}`/user-guide/sets` for how to work with sets.
  Example: `4e15640486d17fd2b67966b97117b9dd` (the set used in the {doc}`/quickstart`)

[UUID]: https://en.wikipedia.org/wiki/Universally_unique_identifier
[ADR-UUID-Sets]: https://iffmd.fz-juelich.de/_Xq33EeLT0yeqOEcWBQnzQ
[ADR-UUIDs-Hashes]: https://iffmd.fz-juelich.de/wOmOgF2-QIe14KUuhnHTvA

Extractor
: An *extractor* is a function that calculates a *value* of a variable of interest.
  The only input to the extractor is the UUID of a run.
  The output of an extractor is solely defined by the extractor (semantics, data format, units, etc.).
  Extractors may be used by analyses for data, as well as metadata.
  For example, one analysis may use the number of threads as data on an axis of a plot, while another study may
  filter runs with a particular number of threads and use entirely different variables for a plot.
  Example: `nthreads`, `simulation_time`

  ```{uml}
  !include <C4/C4_Component>
  HIDE_STEREOTYPE()
  LAYOUT_LANDSCAPE()
  Component(run, "12b3-e2…ec30", "run")
  Component(extractor, "simulation_time", "extractor")
  Component(value, "42.23", "value")
  Rel(run, extractor, "read by")
  Rel(extractor, value, "extracts /\ncalculates")
  ```

  :::{note}
  Extractors may also be cascaded.
  So extractors with complex output may be re-used by extractors with more specific simple value extraction.
  For example, one extractor may return the environment variables as a dictionary (separate extractor
  definition) and a `nprocesses` extractor may use the `SLURM_STEP_NUM_TASKS`, `SLURM_NTASKS`, `SLURM_NPROCS`
  or `MPI_RANKS` environment variable from the returned data structure.
  :::

  See {doc}`/user-guide/creating-a-plot` for how variables are defined and {doc}`/user-guide/extending` for
  writing your own extractors.

Analysis
: Looking at different variables and creating, e.g., a table or plot.
  An analysis defines which variables are required (without definition) and calculates a result.
  It has to handle the output of the configured extractors.
  The result can then be visualized as plot, table, etc.
  The inputs to an analysis are

  * the *current set* as the input data definition and
  * the *config* for the definition of variables.

  Example: a strong scaling plot

  ```{uml}
  !include <C4/C4_Component>
  HIDE_STEREOTYPE()
  LAYOUT_LANDSCAPE()
  Component(set, "af42…d3", "UUID set")
  Component(config, "vars", "bennch.yaml")
  Component(analysis, "scaling plot", "analysis")
  Component(extractors, "Extractors")
  Component_Ext(data, "data", "source data-dump\nand cached values")
  Component(plot, "plot")
  Component(table, "table", "csv / md / …")
  Rel(set, analysis, "defines data for")
  Rel(config, analysis, "defines variables")
  Rel_D(extractors, analysis, "used by")
  Rel_U(data, analysis, "")
  Rel(analysis, plot, "produces")
  Rel(analysis, table, "exports")
  ```

Study
: In a *study* multiple analyses may share configuration and variable definitions.
  A study usually lives in a single directory and thereby may contain input definitions as well as results and
  conclusions, etc.
  It is used to define the documentation of conclusions, etc.

## Configuration scopes

Some base setup has to be known to the bennch tools, so that data can be found and variables of interest are
defined, etc.
As these can vary between different projects, beNNch configuration is meant to be read from multiple sources,
where a more narrow scope always overrides a broader scope.
That is, a variable defined in the user's home directory (user scope) will be overwritten by a definition of the
same variable in the local directory (project scope).

1. Package defaults
2. `$XDG_CONFIG_HOME`
3. `./bennch.yaml` (current working directory) contains the definitions specific to the current study
   * may include group definitions

:::{note}
The scopes above describe the intended design.
In the current implementation, `bennch-plot` reads the data and variable definitions only from `bennch.yaml` in
the current working directory; package defaults and `$XDG_CONFIG_HOME` are not loaded for them. Plot sources
are read from both, see {doc}`/user-guide/extending`.
:::

### The `bennch.yaml` file

`bennch-plot` reads the project configuration `bennch.yaml` from the **current working directory**.
All commands should therefore be executed from the directory containing this file.

```yaml
version: "1.0"
source: {host: jureca, path: /p/data1/.../bennch-datadump/}
vars:
  time_simulate: {path: 0*_bench/work/stdout, parser: grep -i time_simulate | cut -f2, cast: float}
views:            # plot sources, see the user guide on own plots
  - path: plots
```

`version` is the format version of the file. Commands that read, fetch or plot never write `bennch.yaml`; only
setup commands, whose purpose is to change the configuration (for example `bennch-plot view add-path`), change
it. They edit it in place and keep comments and formatting of the other entries (ADR 0003).

:::{note}
The file was called `config.yaml` before. Without `bennch.yaml` it is still read, with a warning;
`bennch-plot config migrate` creates `bennch.yaml` from it, keeping its comments. If both files exist,
`config.yaml` is ignored.
:::

### The `state.yaml` file

The working state of a study directory, currently the *current set* (`current_set`), is kept in `state.yaml` next
to `bennch.yaml`.
Commands that change the current set (for example `bennch-plot set add`) write `state.yaml` when they finish
successfully; if a command fails with an exception, the file is not written.

```yaml
current_set:
  setid: 4e15640486d17fd2b67966b97117b9dd
```

Without `state.yaml` (or without a `setid` in it) the current set is the empty set
`d751713988987e9331980363e24189ce`.

:::{note}
Older versions stored `current_set` in the project configuration (`config.yaml`).
That entry is ignored now; select the set again with `bennch-plot set select <setid>` and remove the entry.
:::

See {doc}`/remote-setup` for the `source` section and {doc}`/user-guide/creating-a-plot` for the `vars` section.
