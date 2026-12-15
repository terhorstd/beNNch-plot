# Building the documentation

The documentation is written in [MyST Markdown](https://myst-parser.readthedocs.io/) and built with
[Sphinx](https://www.sphinx-doc.org/). Pages in reStructuredText (`.rst`) are supported as well, so both
formats can be mixed.

## Install the documentation dependencies

The `docs` extra installs Sphinx and all extensions used by the documentation. From the repository root:

```shell
pip install -e ".[docs]"
```

## Build the HTML pages

```shell
make -C docs html
```

The result is written to `docs/_build/html/index.html`. Run `make -C docs clean` to remove previous build
output, for example after changing the table of contents.

## Diagrams

Diagrams are written as PlantUML inside the pages, using the `uml` directive:

````markdown
```{uml}
Alice -> Bob : hello
```
````

They are rendered while the documentation is built; rendered images are not stored in the repository.
By default the local `plantuml` command is used, which requires Java, PlantUML and Graphviz (for the diagram
layout), for example on Debian/Ubuntu:

```shell
sudo apt install plantuml graphviz
```

Two environment variables change the renderer:

`PLANTUML`
: Command to run a local PlantUML, for example `PLANTUML="java -jar /opt/plantuml/plantuml.jar"`.

`PLANTUML_SERVER`
: URL of a PlantUML server. If set, diagrams are rendered by that server instead of locally, and no Java
  installation is needed. The script `docs/_ext/plantuml_server.py` handles the requests.

```shell
PLANTUML_SERVER=https://www.plantuml.com/plantuml make -C docs html
```

:::{warning}
With `PLANTUML_SERVER` the diagram sources are sent to that server. Use a self-hosted server if the
diagrams must not leave your network.
:::

## Continuous integration

The GitHub Actions workflow `.github/workflows/docs.yml` builds the documentation on pull requests, on pushes to
the configured branch and on manual runs. It renders the diagrams with a pinned PlantUML release (set in `PLANTUML_VERSION`)
using Java and Graphviz on the runner, so no diagram source leaves the runner.

Sphinx warnings are shown in the log but do not fail the job, with one exception: if a diagram cannot be rendered,
the job fails. Each workflow run keeps two artifacts for 14 days:

`docs-html`
: The built HTML pages.

`sphinx-logs`
: The full build output (`build.log`) and the Sphinx warnings (`warnings.log`). It is uploaded even when the
  build fails.

## Reference pages

The {doc}`/reference/cli` and the {doc}`/reference/api` are generated from the source code with
[sphinx-click](https://sphinx-click.readthedocs.io/) and `sphinx.ext.autodoc`. Docstrings follow the
numpy convention. When adding a new module, add an `automodule` entry for it to `docs/reference/api.md`.
