"""
Sphinx configuration for the beNNch-plot documentation.

Build with ``make -C docs html`` after ``pip install -e ".[docs]"``.

PlantUML diagrams are rendered at build time. By default the local ``plantuml``
command is used. Two environment variables change that:

``PLANTUML``
    Command for a local renderer,
    e.g. ``"java -jar /opt/plantuml/plantuml.jar"``.
``PLANTUML_SERVER``
    URL of a PlantUML server, e.g. ``https://www.plantuml.com/plantuml``. When
    set, diagrams are sent to that server instead of rendered locally.
"""

# Sphinx reads its settings from module variables with fixed lower-case names.
# pylint: disable=invalid-name

import os
import sys
from pathlib import Path

import bennch.plot.cli  # noqa: F401  # pylint: disable=unused-import
from bennch.plot import __version__

# Import all modules (bennch.plot.cli imports nearly all of them) before
# autodoc runs: Sphinx 9 writes source-text annotations back into
# ``pydantic.BaseModel.__annotations__`` while documenting pydantic models, so
# pydantic model classes created after that point fail with
# "The type annotation for `__pydantic_extra__` must be `dict[str, ...]`".

# -- Project information -----------------------------------------------------

project = "beNNch-plot"
author = "Jasper Albers, Anno Kurth, Dennis Terhorst, Jari Pronold"
copyright = "2021, Forschungszentrum Jülich GmbH, INM-6"  # pylint: disable=redefined-builtin
version = release = __version__

# -- General configuration ---------------------------------------------------

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx_click",
    "sphinxcontrib.plantuml",
]

source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store", "TODO.md"]

# -- MyST (Markdown) ---------------------------------------------------------

myst_enable_extensions = [
    "colon_fence",  # ::: fenced directives, close to the HedgeDoc ::: blocks
    "deflist",  # "Term\n: definition" lists used in the concepts page
]
myst_heading_anchors = 3  # allow [text](#section-title) links within and across pages

# -- autodoc / napoleon ------------------------------------------------------

napoleon_google_docstring = False
napoleon_numpy_docstring = True  # pydocstyle enforces the numpy convention
napoleon_use_ivar = True  # avoid duplicate entries for documented dataclass attributes
autodoc_member_order = "bysource"
autodoc_default_options = {
    "members": True,
    "undoc-members": True,
    "show-inheritance": True,
}

# -- PlantUML ----------------------------------------------------------------

_plantuml_server = os.environ.get("PLANTUML_SERVER")
plantuml: str | list[str]  # sphinxcontrib-plantuml accepts a command string or an argument list
if _plantuml_server:
    plantuml = [sys.executable, str(Path(__file__).parent / "_ext" / "plantuml_server.py"), _plantuml_server]
else:
    plantuml = os.environ.get("PLANTUML", "plantuml")
plantuml_output_format = "svg_img"

# -- HTML output -------------------------------------------------------------

html_theme = "sphinx_rtd_theme"
html_title = f"{project} {release}"
