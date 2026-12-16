# Creating a plot


beNNch-plot retrieves values from benchmark runs stored in a datadump, extracts the variables needed for the analysis,
and generates a plot from the current set of runs.
Creating a scaling plot takes these steps:

1. [Set up the configuration](#1-set-up-the-configuration): specify where the data lives.
2. [Define the variables](#2-define-the-variables): specify how to extract the required values.
3. [Build a set of runs](#3-build-a-set-of-runs): select the benchmark runs to analyze.
4. [Create the plot](#4-create-the-plot): detect the scaling dimension and generate the figure.

For a first complete example, see the {doc}`/quickstart`.

The plot style is fixed in the plot definition. The output file type is chosen with `--type` (`png`, `pdf` or `svg`).

## 1. Set up the configuration

The configuration is read from `bennch.yaml` in the current working directory, see {doc}`/concepts`.
The datadump `source:` section is described in {doc}`/remote-setup`.

A ready-to-use configuration (`config.yaml`, the former name of `bennch.yaml`, still read) is provided in the
`examples/doc-plots` directory of
[this fork of the beNNch-plot repository](https://github.com/rihammohamed666/beNNch-plot).
It already contains the variable definitions required to generate thread, task and node scaling plots,
including the detailed simulation phase timers.
When using this configuration, no additional variable definitions are needed and you can proceed directly to
building a set of runs ({doc}`/user-guide/sets`).

:::{warning}
The repository location above is a temporary draft location.
:::

Besides the `source:` section, plotting requires the variable definitions described in the next section.

## 2. Define the variables

The `vars` section of `bennch.yaml` defines which values are extracted from individual benchmark runs
and how they are retrieved.
If you are using the provided example configuration, no additional variable definitions are required.

### How variable extraction works

The simplest extraction mechanism uses a shell-based `parser`.
Each variable is defined through three parameters:

| Parameter | Purpose |
| --- | --- |
| `path` | Path or file pattern within the benchmark archive. |
| `parser` | Shell command that extracts the desired value from the selected file. |
| `cast` | Data type to which the extracted value is converted (for example `int`, `float`, `str`). |

beNNch-plot feeds the contents of the selected file to the standard input of the parser
and casts its standard output to the specified data type.

For example, to extract the time spent connecting the network:

```yaml
vars:
  py_time_connect:
    path: 0*_bench/work/data/logfile_0
    parser: awk '/^py_time_connect[[:space:]]/ {print $2; exit}'
    cast: float
```

In this example, beNNch-plot retrieves `logfile_0` from the benchmark archive, extracts the value associated with
`py_time_connect`, and converts it to a floating-point number.

A configuration can contain many such definitions, for example:

```yaml
source:
  host: hambach
  path: /projects/bennch-data/bennch-datadump/
vars:
  local_spike_counter:
    path: 0*_bench/work/stdout
    parser: grep -i local_spike_counter | cut -f2
    cast: int
  PIPELINE_ID:
    path: 0*_bench/work/metadata/env-vars.out
    parser: grep -i CI_PIPELINE_ID= | cut -d= -f2
    cast: int
# ...
```

The `parser` extractor is the simplest one.
Extractors implemented in Python are described in {doc}`/user-guide/extending`.

### Variables needed for scaling plots

Each scaling plot consists of panels; it fetches its x-axis variable plus the variables of its panels:

| Purpose | Variables |
| --- | --- |
| x axis (one per plot) | `local_num_threads` (`thread-scaling`), `tasks_per_node` (`task-scaling`), `num_nodes` (`node-scaling`) |
| Runtime panel | `py_time_create`, `py_time_connect`, `time_simulate` |
| Real-time factor panel | `time_simulate`, `model_time_sim` |
| Simulation phase panel (optional) | `time_update`, `time_collocate_spike_data`, `time_communicate_spike_data`, `time_deliver_spike_data`, `time_omp_synchronization_simulation`, `time_mpi_synchronization` |

The phase breakdown timers are optional.
If any of them is unavailable for any run, the figure is generated without the detailed breakdown panel.

### Defining and testing a new variable

1. **Locate the file** inside a benchmark archive that contains the desired value.
   For a given UUID locate the corresponding data file in the configured datadump.
   Locate the file that contains the value for the new variable that should be extracted.
   ```shell
   tar -tzf <uuid>.tgz
   ```

   Since the contents of the data is defined by the model, some tarballs may
   have files in different paths, or use slightly different names named with
   additional suffix or prefix. The parser extractor allows wildcards in paths
   that also span directories (see `tar --wildcards --wildcards-match-slash`)

   For example: paths seen in different tarballs may be:
   ```
   000024_bench/work/data/logfile_0
   000024_bench/work/logfile_0.dat
   000024_bench/work/data/942d68ac-5c5a-40d5-af4c-870c7406f450/recordings/c572184734e062f2e12852c1e38c8edf_logfile_0
   ```
   Configure the parser extractor with path: `0*_bench/work/*logfile_0*` to
   catch all of these.

2. **Test the parser manually** on one run until it prints exactly the value to extract.
   For example, to extract a simulation timer (replace `<uuid>` with an actual run UUID):

   ```shell
   ssh hambach "cd /projects/bennch-data/bennch-datadump/; \
     tar --wildcards -zxOf <uuid>.tgz 0*_bench/work/data/logfile_0 | grep '^time_simulate_cpu ' | cut -f2 -d' '"
   ```

3. **Add the variable definition** under `vars` in `bennch.yaml`, using the tested `path`, `parser` and an
   appropriate `cast`. For example

   ```yaml
   vars:
     time_simulate:
       path: '0*_bench/work/*logfile_0*'
       parser: grep '^time_simulate_cpu ' | cut -f2 -d' '"
       cast: float
   ```
4. **Verify the extraction through beNNch-plot**:

   For example:
   ```shell
   bennch-plot get variable <uuid> time_simulate
   ```

## 3. Build a set of runs

The plot uses the runs in the current set. How to create a set and add runs to it is described in
{doc}`/user-guide/sets`.

## 4. Create the plot

Once the configuration and the current set are ready, save the built-in plot that matches the dimension your runs
scale over, from the directory containing `bennch.yaml`:

```shell
bennch-plot view save --type png thread-scaling --xscale log --yscale linear
```

The options `--xscale` and `--yscale` set the scaling of the x axis and the y axis.
Each accepts either `log` or `linear` and defaults to `log`.
Options of `view save` itself (`--type`, `--output`, `--dpi`) go before the plot name, options of the plot after it.
`bennch-plot view save thread-scaling --help` lists the options of the plot, `bennch-plot view list` all available
plots (see {doc}`/user-guide/extending` for writing your own).

The command fetches all variables required by the plot for every run in the current set and writes the figure to
the current directory.
If something goes wrong, see {doc}`/user-guide/debugging`.

### Built-in scaling plots

Choose the plot by the variable that varies across the runs of your set:

| Variable that varies | Plot | Default output file |
| --- | --- | --- |
| `num_nodes` | `node-scaling` | `node_scaling_plot.png` |
| `tasks_per_node` | `task-scaling` | `task_scaling_plot.png` |
| `local_num_threads` | `thread-scaling` | `thread_scaling_plot.png` |

To look at any two variables without averaging, the `simple` plot draws one marker per run:

```shell
bennch-plot view save simple --xvar num_nodes --yvar time_simulate --yscale log
```

Both `--xvar` and `--yvar` take names of variables defined under `vars`; `--xscale` and `--yscale` default to
`linear`.

The scaling plots average all runs with the same value of that variable.
It does not check that the other layout variables are constant, nor that the runs constitute a scientifically
controlled strong- or weak-scaling experiment.
Select comparable runs appropriate to the intended analysis.

:::{note}
The former command `bennch-plot scaling-auto` detected the varying variable automatically.
It still works, but is deprecated and prints a `FutureWarning`; automatic detection will return as part of the
`view` commands later.
:::

:::{note} Figure metadata
Bennch-plot writes various fields of metadata into the stored images. Using ImageMagick's `identify` command one can extract the metadata and directly parse the json:

```shell
identify -format '%[bennch-meta]' node_scaling_plot.png  | jq
```
The output may look like this:
```
{
  "version": "2.0",
  "plot": "node-scaling",
  "setid": "b9ac0a0c34a21a32fd966127458a6940",
  "uuids": [
    "0ff29956-a9fd-410d-a992-b08894b12075",
    "1db711d9-bcc5-4374-87e6-d8f9dc133464",
    "38caec0b-c2b3-4937-86b5-82e8eeb94c25",
    "426c20a9-f8b4-4ac3-b1cf-6c363dbbda9d",
    "427e0172-b686-49f6-b003-0c915242f119",
    "445d5676-3644-4814-98dd-c49dbbba957f",
    "53501d33-7461-4406-89d5-bdf93b39f000",
    "55f9e685-f871-4f2d-bbaf-e9f17de6ea38",
    "85b5d2e4-8235-4fe8-a745-444fe56d6bcd",
    "9d95d083-2ce9-45ad-9cb5-3dd6c25ac888",
    "9fd06cbe-ee06-49e8-90fb-f3d6ed5b381c",
    "a1ff0ebc-e930-4fad-b3c1-e0cb8fd7e1cd",
    "b609ba8f-a781-423e-825b-51fc42749f75",
    "be02d1d5-d46d-47f0-9df5-7b64a8477835",
    "c983f206-3acf-4569-974e-f327a5d2278a",
    "cd09ded0-3190-44b5-8f95-97104ca06c55",
    "e5c84b62-024e-4f08-b478-2eadc3d3ed68",
    "ff528182-0152-449c-abb2-30b28bcf8f61"
  ],
  "definition": "bennch.plot.builtins.scaling.NodeScalingPlot",
  "source_digest": "5d2c…",
  "options": {"xscale": "log", "yscale": "log"},
  "key": "9b1e…",
  …
}
```

`definition` names the class that drew the figure (`local:<file name>:<class>` for a plot file of the current
directory), `options` the plot options used. `source_digest` changes whenever the source files defining the plot
change, and `key` whenever the definition, its source or the options change; together with `setid` it identifies
how the figure was made (see ADR 0002).

This allows to extract and reformat data directly from the plot:
```
identify -format '%[bennch-meta]' node_scaling_plot.png  | jq '[.data | to_entries[] | [(.key | tonumber), .value.time_simulate]]'
[
  [
    64,
    30.67702101
  ],
  [
    8,
    10.225132496333332
  ],
  [
    4,
    8.817951022666668
  ],
  [
    32,
    18.237648892
  ],
  [
    12,
    11.366220046333334
  ],
  [
    24,
    15.707878764
  ]
]
```
:::
### Reading the figure

After detecting the scaling dimension, beNNch-plot retrieves the remaining variables, averages repeated runs with
the same layout and saves the figure in the current directory.
The example figure is shown in the {doc}`/quickstart`.

| Panel | What it shows |
| --- | --- |
| Left | Wall-clock time for network construction and state propagation. |
| Top right | Real-time factor (simulation runtime divided by simulated model time), with a reference line for ideal scaling. |
| Bottom right | Relative time spent in each simulation phase, when detailed phase timers are available. |

The set ID is printed along the right edge of the figure, so the selection of benchmark runs can be identified later.
See {doc}`/user-guide/sets` for what the set ID does and does not allow you to reconstruct.
