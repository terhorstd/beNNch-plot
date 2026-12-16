# Python API reference

`bennch.plot` is a [namespace package](https://packaging.python.org/en/latest/guides/packaging-namespace-packages/)
in the `bennch` namespace. This page is generated from the docstrings in the source code.

<!--
bennch.plot.benchmarkplots is not listed: it is a legacy script that reads a hard-coded file at import time,
so autodoc cannot import it.
-->

The command line interface in `bennch.plot.cli` is documented in the {doc}`cli`.

## Configuration

```{eval-rst}
.. automodule:: bennch.plot.config

.. automodule:: bennch.plot.io.config

.. automodule:: bennch.plot.io.config.models

.. automodule:: bennch.plot.io.state

.. automodule:: bennch.plot.io.state.models
```

## Sets and data models

```{eval-rst}
.. automodule:: bennch.plot.models
```

## Data access

```{eval-rst}
.. automodule:: bennch.plot.io

.. automodule:: bennch.plot.io.tarball

.. automodule:: bennch.plot.io.uuids

.. automodule:: bennch.plot.io.csv
```

## Plots

```{eval-rst}
.. automodule:: bennch.plot.view

.. automodule:: bennch.plot.view.definition

.. automodule:: bennch.plot.view.options

.. automodule:: bennch.plot.plotter


.. automodule:: bennch.plot.builtins.scaling

.. automodule:: bennch.plot.builtins.simple

.. automodule:: bennch.plot.io.classes

.. automodule:: bennch.plot.io.classes.files

.. automodule:: bennch.plot.view.doc_plot

.. automodule:: bennch.plot.view.models
```

## Legacy plotting API

The `bennchplot` module provides the original `plot_main` and `plot_fractions` functions used by the
scripts in the `examples` directory.

```{eval-rst}
.. automodule:: bennch.plot.bennchplot

.. automodule:: bennch.plot.plot_params

.. automodule:: bennch.plot.mpltools
```
