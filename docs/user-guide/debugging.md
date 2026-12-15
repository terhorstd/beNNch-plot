# Debugging

Mechanics used to fetch data from the datadump, caching, set definitions and the actual plot functions can be
intricate.
To help distinguish problems in data retrieval, extraction, set management and plot generation, each module can
separately be set to `DEBUG` logging level with the global `--debug` option
(see {doc}`/user-guide/command-line`).

## Debug output per module

The most useful modules to look at are listed in the following table.

| Module | Task | What to inspect |
| --- | --- | --- |
| `bennch.plot.io.tarball` | Calls extractor functions on datadump files. | Usually the most compute-intensive steps. Shows progress when accessing the raw data files, which functions and extractors are called, and how data files are accessed. |
| `bennch.plot.cli` | Command line interface. | How arguments are handled and which highest-level steps are called from `bennch.plot`. |
| `bennch.plot.builtins` | Built-in plot definitions. | Calculation of values and plot generation steps. |
| `bennch.plot.io.classes` | Finding plot definitions by name. | Which files are scanned and imported, and why a file is skipped. |
| `bennch.plot.models` | Set definitions and the local set cache. | The current set selection and the files the set cache loads. |

Since modules can be quite verbose, it may not be advisable to enable debug output on many modules at the same time.
It is easily possible, though, by repeating the option:

```shell
bennch-plot --debug bennch.plot.cli --debug bennch.plot.io.tarball view save thread-scaling
```

## Common problems

| Symptom | Cause and suggested fix |
| --- | --- |
| `KeyError: Variable not known: [...]` (from `bennch-plot get variables`) | A requested variable is missing under `vars` in `config.yaml`. Check its definition, see {doc}`/user-guide/creating-a-plot`. |
| `FAILED: UUID=..., value='', cast=int` | The parser returned an empty or non-numeric value that could not be cast. Check the archive `path` and test the parser manually for that run, see [Defining and testing a new variable](/user-guide/creating-a-plot.md#defining-and-testing-a-new-variable). |

:::{note}
The error messages of the planned automatic scaling detection (for example "None of ... varies across the runs in
this set") are not listed because that feature is not available yet.
They are described together with the planned feature in {doc}`/user-guide/creating-a-plot`.
:::

## Checking the set cache

If a problem with set storage is suspected, first notify the developers.
Then ask `bennch-plot` to validate its setid storage:

```shell
bennch-plot set fsck
```

Example output:

```text
d69351d96c6f85adcc22290fbea6a142: OK
d751713988987e9331980363e24189ce: OK
f29bc8cbc9bea5520e322971b6a0a87c: OK
04b04b3dca825367331fb87356b890b9: OK
d5d7d1f2a1e87d1a606d5bb7be6a0986: OK
48981a3b28336f048fe939cf38ce8908: OK
True
```

Each stored set is listed with `OK` or `FAILED`, followed by `True` if all entries are consistent.
If not all entries are `OK`, the setid cache is corrupted.
Check which files may be loaded and understand why files were changed on disk.
The following command shows the current set ID and the cache paths used when loading it:

```shell
bennch-plot --debug bennch.plot.models set show
```

```text
INFO:bennch.plot.cli:increasing debugging level on bennch.plot.models
INFO:bennch.plot.cli:current set is setid='d5d7d1f2a1e87d1a606d5bb7be6a0986'
DEBUG:bennch.plot.models:SetCache
DEBUG:bennch.plot.models:BeNNch SetCache cache location: $HOME/.local/share/bennch-plot/sets (exists: True)
DEBUG:bennch.plot.models:loading set from $HOME/.local/share/bennch-plot/sets/v1.0-md5/d5d7d1f2a1e87d1a606d5bb7be6a0986.yaml
[
  "875674b6-5713-4867-b69b-1d0b90aaa8e4",
  "dbe6fef3-d807-4de1-8475-b90cd96cfacd"
]
```

See {doc}`/user-guide/sets` for how sets, setids and the cache relate to each other.

## Debugging plot scripts

Plot definitions are debugged with the same mechanism.
Enable `DEBUG` output for `bennch.plot.builtins` (or the module of your own plot) to follow value calculation and plot generation, and for
`bennch.plot.io.tarball` to see which data is fetched from the datadump:

```shell
bennch-plot --debug bennch.plot.builtins --debug bennch.plot.io.tarball view save thread-scaling
```
