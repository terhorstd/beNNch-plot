# Working with sets

beNNch-plot uses the concept of the *current set* to collect multiple runs of interest into a common context,
so that the same selection can be reused for different plots.
Sets are always referenced by their 32-character hexadecimal set ID (`setid`).
The current set is recorded in `state.yaml` in the current working directory; see {doc}`/concepts` for the
definitions of run UUID, set and set ID and for how `bennch.yaml` and `state.yaml` are read and written.

Requirements:

- A basic `bennch.yaml` in your current working directory with a minimal configuration
  (see {doc}`/remote-setup` for the `source:` section):

  ```yaml
  source:
    host: x
    path: y
  vars: {}
  ```

## Creating a new set

A new empty set is created with

```shell
bennch-plot set new
```

It returns the set ID of the new set and selects it as the *current set* in `state.yaml`:

```shell
cat state.yaml
```

```text
current_set:
  setid: d751713988987e9331980363e24189ce
```

## Adding runs

### From command line arguments

One or more UUIDs can be added to the current set by calling

```shell
bennch-plot set add 59e2f3bd-10a6-4a59-8c16-86c7bb824f3b 99a872ce-ce41-4de7-a331-7123956b1b1c
```

### From files

When UUIDs are stored in a file or text, they can be extracted with the `from` command.
Assume a file `description.txt` with the following content:

```text
…
We used the runs with identifiers 875674b6-5713-4867-b69b-1d0b90aaa8e4 and
dbe6fef3-d807-4de1-8475-b90cd96cfacd.
…
```

```shell
bennch-plot set from description.txt
```

The input is read as plain text and every match of the UUID pattern is collected, so the file does not need to be
formatted in any special way.
Note that this also matches UUIDs in comments and other unexpected places.

:::{note}
`set from` forms a *new* set from the UUIDs found in the input and selects it as the current set;
it does not add to the previously selected set.
Use `set add` to extend the current set.
If a set with the same content is already stored locally, add `--overwrite` to re-write it.
:::

### From standard input

The special filename `-` streams text from standard input.
For example:

```shell
bennch-plot set from - <<ENDOFTEXT
Some literal text with UUIDs 398214b4-85bf-4f18-b1fe-0a068564110a and
36e0d80c-275b-4c9f-aa38-094d57d6b9fa here.
ENDOFTEXT
```

See "Redirection" in the bash manual page (`man bash`) for more options.
This feature is especially useful for copy-pasting sets from web pages or chat messages when used with a pipe.
Copy the text to the clipboard (Ctrl-C), then use `xclip` to paste it into the set:

```shell
xclip --out | bennch-plot set from -
```

## Viewing the current set

To view the UUIDs in the current set call

```shell
bennch-plot set show
```

```text
[
  "875674b6-5713-4867-b69b-1d0b90aaa8e4",
  "dbe6fef3-d807-4de1-8475-b90cd96cfacd"
]
```

If you just created a new set, the resulting list is empty (`[]`).
As a convenience there is also a plain output format using the `--flat` flag.
It prints a flat list of newline-separated UUIDs, which is simpler to use, for example, in shell scripts
or for saving a list of runs:

```shell
bennch-plot set show --flat
```

## Removing runs

A single run is removed from the current set with

```shell
bennch-plot set rm <uuid>
```

## Selecting and managing sets

The list of UUIDs of every set that was your current set at some point is stored on your system.
To return to a previous selection, change your current set with

```shell
bennch-plot set select d751713988987e9331980363e24189ce
```

The set ID may be abbreviated as long as it identifies exactly one stored set.
If no stored set or more than one stored set matches, the command fails with an error message.
`bennch-plot set like <pattern>` lists the stored set IDs that match a pattern (one per line)
without changing the current set.

The following table summarizes the set commands:

| Task | Command |
| --- | --- |
| Create a new empty set | `bennch-plot set new` |
| Add runs | `bennch-plot set add <uuid>…` |
| Create a set from the UUIDs found in a text file (or `-` for stdin) | `bennch-plot set from <file>` |
| Remove a run | `bennch-plot set rm <uuid>` |
| Show UUIDs as a JSON-style list | `bennch-plot set show` |
| Show newline-separated UUIDs | `bennch-plot set show --flat` |
| Select a previously cached set | `bennch-plot set select <setid>` |
| List cached sets matching a pattern | `bennch-plot set like <pattern>` |
| Import a set definition from the datadump | `bennch-plot set import <setid>` |
| Export the current set definition to the datadump | `bennch-plot set export` |

:::{note}
Every modification selects the resulting set (with its new set ID) as the current set.
Previously selected sets stay stored locally, so they can be selected again without rebuilding the UUID list.
:::

To check the local set storage for corruption see {doc}`/user-guide/debugging`.

## Reproducibility and sharing

The set ID can *identify* a set, but the list of UUIDs cannot be reconstructed from the set ID alone.
The most resilient way to communicate a set is therefore to communicate the UUIDs themselves.
Another person loading the list can check that the sets are equal by making sure the resulting set ID is the same
as yours.

This has a number of consequences:

- For understanding the data that went into plots, the set ID can uniquely identify plots made from the same runs.
- Set IDs should be used for communication of the base data set within the group and to reference the data used in
  each study.
- For reproducibility, and especially for publications, the lists of UUIDs have to be communicated.

### Sharing within a group

Within the group of people accessing the same data source (the datadump), set definitions can be pulled and pushed with
the `import` and `export` subcommands.
`export` writes the current set as a `uuidmap.txt` file into a directory named after the set ID next to the run
tarballs in the datadump; `import` reads it back and selects the set.
Both commands use the `source:` section of `bennch.yaml` and access the datadump host via SSH
(see {doc}`/remote-setup`).

```shell
# Sender
bennch-plot set export

# Recipient
bennch-plot set import <setid>
```

`import` fails if the UUIDs in the remote file do not produce the requested set ID.
`export` creates a new directory on the remote side and fails if one for this set ID already exists.
Add `--overwrite` to `import` to re-write a set that is already stored locally.

:::{danger}
This mechanism needs to be re-thought.
Sharing of set IDs via a Git repository would automatically provide access management and make review-based data
management possible.
The design is under discussion.
:::

:::{note}
For publications, the corresponding set files need to be added to the supplementary materials, together with the raw
data (`UUID.tar.gz` files).
How to produce these set files for publication is not yet documented.
:::
