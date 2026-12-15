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

:::{note}
Writing own plot definitions is not yet documented.
Built-in plot definitions live in `bennch.plot.view.plot_classes`.
:::
