# Command line usage

Most functionality of beNNch-plot is available on the command line through the `bennch-plot` command.
To get an overview or detailed help for a command, add the `--help` flag to your command.
For example, the overall `bennch-plot` help and the detailed help for the `get` subcommand can be shown by typing:

```shell
bennch-plot --help
bennch-plot get --help
```

The commands are organized in groups, for example `get` (fetch metadata for given runs), `set` (manage the
*current set* of runs, see {doc}`/user-guide/sets`), `config` (inspect the loaded configuration) and `view` (list and
save plots).

Plots are selected by name:

```shell
bennch-plot view list
bennch-plot view save --type png thread-scaling --xscale log --yscale linear
```

Creating plots is described in {doc}`/user-guide/creating-a-plot`, writing own plot definitions in
{doc}`/user-guide/extending`.

## Global options

The group-level option `--debug` (short form `-d`) increases the logging level to `DEBUG` for the given Python module.
It must be given before the subcommand and can be repeated to debug several modules at once:

```shell
bennch-plot --debug bennch.plot.models set show
```

See {doc}`/user-guide/debugging` for the available modules and how to read the output.

## Reference

The complete, automatically generated list of commands and options is available in the
{doc}`command line reference </reference/cli>`.
