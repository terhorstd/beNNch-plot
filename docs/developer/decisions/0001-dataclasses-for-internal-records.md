# ADR 0001: Dataclasses for internal records, pydantic at boundaries

- **Status:** Accepted
- **Date:** 2026-12-15
- **Scope:** `bennch.plot.io.classes`, `bennch.plot.view.definition`

## Context

beNNch-plot uses pydantic models for its data structures: `Config`, `UserConfig` and `ViewsConfig`
(`bennch.plot.io.config.models`), `State` (`bennch.plot.io.state.models`) and `PlotMetadata`
(`bennch.plot.models`).
All of them cross a boundary of the program: they are read from YAML files, written to YAML files, read from
environment variables (`ViewsConfig` via pydantic-settings) or embedded as JSON into PNG files.
There, pydantic does real work: it validates untrusted input, converts types, reports readable errors and
serializes the result.

The plot loader and the plot definition contract introduced records of a different kind:

`FileScan` (`bennch.plot.io.classes.files`)
: The result of statically scanning a Python file: path, candidate flag, literal plot names and an optional error.
  It is created and read only by the loader itself.

`PlotEntry` (`bennch.plot.io.classes`)
: One row of the plot lookup and of `bennch-plot view list`. Its `cls` field holds a live class object
  (`type[PlotDefinition]`) imported from a user file.

`RenderedPlot` (`bennch.plot.view.definition`)
: Created by `bennch.plot.plotter.Plotter.render()` around `PlotDefinition.render()`. It holds a matplotlib
  `Figure`, the `PlotMetadata` and the default file name.

None of these records is ever persisted, loaded from a file or built from user input.

## Decision

Records that cross a boundary of the program (files, environment, embedded metadata) are pydantic models.
Internal value objects that only pass data between parts of the program are frozen standard-library
dataclasses (`@dataclass(frozen=True)`).

Accordingly, `FileScan`, `PlotEntry` and `RenderedPlot` are frozen dataclasses.

## Consequences

Positive:

- The records are immutable; derived variants are created with `dataclasses.replace()`, e.g. marking an entry as
  shadowed in `PlotResolver.entries()`.
- No validation runs when records are created. Validation would only repeat checks the creating code already
  guarantees, and `view list` creates one entry per definition per layer.
- Fields can hold arbitrary objects. pydantic can validate `type[PlotDefinition]`, but a matplotlib `Figure`
  requires `arbitrary_types_allowed`, which disables checking for that field anyway.
- `bennch.plot.view.definition` is imported by every user plot file. Keeping its records to plain dataclasses keeps
  the plot contract small and does not expose further pydantic concepts to plot authors.
  `PlotOption` (`bennch.plot.view.options`), also used by plot files, is a pydantic model and follows the rule:
  plot authors declare options in their own files, so they are validated input; authors only call its
  constructor with keyword arguments.

Negative:

- The code base has two styles of records. The rule above decides which one applies, but contributors have to
  know it.
- Dataclasses provide no JSON serialization. A machine-readable `view list` (for example `--json`) would need an
  explicit conversion or a switch to pydantic.

## Alternatives considered

pydantic models for everything
: `FileScan` and `PlotEntry` as `BaseModel` with `model_config = ConfigDict(frozen=True)`, using
  `model_copy(update=...)` instead of `replace()`; `RenderedPlot` additionally with `arbitrary_types_allowed=True`.
  This gives one record style and free JSON output, at the cost of validation overhead without benefit and an
  exception for the `Figure` field. Not chosen because none of these records crosses a boundary; it is the
  preferred option if such a need arises (e.g. `view list --json`).

Plain classes or named tuples
: No immutability guarantees (plain classes) or no field defaults and `replace()` ergonomics comparable to
  dataclasses (named tuples). Not chosen.
