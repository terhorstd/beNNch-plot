# ADR 0002: Plots are identified by their class and a change-sensitive key

- **Status:** Accepted; the fixed layers (decision 4) and the `<layer>:` prefix of `definition` are amended by
  {doc}`0003-explicit-plot-sources`
- **Date:** 2026-12-16
- **Scope:** `bennch.plot.view.definition`, `bennch.plot.io.classes`, `bennch.plot.plotter`, `PlotMetadata`

## Context

A plot definition is a `PlotDefinition` subclass. Currently it is registered by a class attribute `name`, a string
literal such as `name = "thread-scaling"`:

- `name` is the command line name (`bennch-plot view save thread-scaling`) and the lookup key in the three layers
  (local files, repository, builtins). A plot in an earlier layer with the same `name` shadows the later one.
- Only classes that set `name` in their own body are plots. Abstract bases (`ScalingPlot`) and helpers leave it
  empty; subclasses inheriting a `name` are not listed.
- The static scan of local and repository files (`bennch.plot.io.classes.files.scan_file`) finds the `name`
  literals without importing the files.
- `name` is written as `plot` into the embedded plot metadata and gives the default output file name.

This has drawbacks in a scientific context, where a figure must be traceable to the code that drew it:

- The metadata cannot tell an overridden definition from the original: a local class with `name =
  "thread-scaling"` produces the same `plot` value as the builtin.
- The class name, the reference to how a plot is defined, is not recorded at all; the `name` is an arbitrary label
  that is expected to change more often than the definition.
- A subclass (`class Mine(ThreadScalingPlot)`) is silently not a plot unless it sets its own `name`, although it is
  a different plot.
- Nothing in the metadata changes when the plot code or the plot options change.

For values, the cache already solves the corresponding problem: `cache_key()` (`bennch.plot.io.cache`) is the md5
of the JSON serialization of a pydantic model; `ValueCacheKey(uuid, var: VarConfig)` changes whenever the recipe of
a value (path, parser, cast) changes.

## Decision

1. **The class is the identity of a plot.** A plot is every non-abstract `PlotDefinition` subclass defined (not
   imported) in a plot file or builtin module. The `name` attribute is removed.
2. **Abstract bases are marked in the class statement:** `class ScalingPlot(PlotDefinition, abstract=True)`, read by
   `PlotDefinition.__init_subclass__`. The keyword is visible to the static scan (`ast.ClassDef.keywords`) and is not
   inherited, so subclasses of an abstract base are plots.
3. **The command line name is derived from the class name:** kebab-case without a trailing `Plot`
   (`ThreadScalingPlot` → `thread-scaling`, `SimplePlot` → `simple`, `DocsScalingPlot` → `docs-scaling`). The same
   function is used by the static scan on class names, so lookups still import only matching files. Two classes of
   one layer mapping to the same command line name are reported as an error.
4. **Overriding is by class name across layers**: a local `myplots.ThreadScalingPlot` overrides the builtin
   `bennch.plot.builtins.scaling.ThreadScalingPlot` and keeps the short command line name. `view list --all` shows
   shadowed definitions.
5. **Every rendered plot gets a change-sensitive key**, computed like the cache keys with `cache_key()` from a
   pydantic model:

   ```python
   class PlotKey(BaseModel):
       definition: str          # "bennch.plot.builtins.scaling.ThreadScalingPlot",
                                # "local:plots/myplots.py:ThreadScalingPlot"
       source_digest: str       # hash of the source files of the modules along the MRO
       options: dict[str, Any]  # option values passed to __init__
   ```

   `source_digest` hashes the source files of all modules defining classes in the MRO of the plot class, up to and
   excluding `PlotDefinition`. This covers the class, its bases and the module-level helpers next to them (panels,
   constants).
6. **The plot metadata** (version `2.0`) records `plot` (command line name), `definition` (qualified class name,
   layer, origin), `options`, `source_digest` and `key`, besides `setid` and `uuids`. Together with `setid`, which
   identifies the data, `key` identifies how a figure was made.

## Consequences

Positive:

- The metadata shows which definition drew a figure; an overridden or edited definition yields a different
  `definition` or `key`.
- Subclasses are plots without extra declarations; only the rare abstract base needs a marker.
- The command lines of the builtins stay the same (`thread-scaling`, `task-scaling`, `node-scaling`,
  `docs-scaling`, `simple`).
- Renaming a class is visible in the metadata, which is intended: the class name is the reference to the
  definition.

Negative:

- Renaming a class changes its command line name and output file name; scripts calling `bennch-plot view save`
  must follow.
- The static scan cannot tell plot classes from other classes in a candidate file without importing it. A lookup may
  import a file whose matching class is not a plot and then continue with the next layer; `view list` imports
  candidate files anyway.
- `source_digest` is conservative: any edit of a module along the MRO changes the key, also edits of unrelated
  classes in the same file. Helpers imported from other modules (e.g. `bennch.plot.view.options`, matplotlib) are not
  covered, just as a `VarConfig` key covers the parser command, not the parser's code. A key that changes too often
  is the safe failure in a scientific context: a false "changed" can be checked, a false "unchanged" hides a
  difference.
- Plot metadata version `1.0` files (with `plot` holding the former `name`) stay readable, but carry no key.

## Alternatives considered

Explicit `name` attribute (current state)
: Stable, user-chosen command line names and an explicit registration marker. Rejected because the name is not a
  reference to the definition, overriding is invisible in the metadata, and subclasses need a second declaration.

Exact class name on the command line (`view save ThreadScalingPlot`)
: No naming rule to learn, but long and case-sensitive command lines. Kebab-case keeps the current commands.

Kebab-case of the full class name (`thread-scaling-plot`)
: Simpler rule, but every command line name ends in `-plot`.

Leading underscore for abstract bases (`_ScalingBase`)
: Detectable by the scan, but mixes the meaning "private" with "abstract" and forces renaming public bases.

Digest of the class body only (`inspect.getsource`)
: Misses base classes, panels and constants, which hold most of the scaling logic.

Package version or a manual `version` attribute as digest
: The package version does not cover local and repository files or edits in editable installs; a manual version is
  easily forgotten.
