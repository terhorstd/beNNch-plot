"Tests for loading plot definitions from the three layers."

import sys
from pathlib import Path

import pytest

from bennch.plot.io.classes import (
    BUILTIN,
    LOCAL,
    REPOSITORY,
    FileSource,
    PlotLoadError,
    PlotNotFoundError,
    PlotResolver,
    default_sources,
)
from bennch.plot.io.classes.files import module_name, scan_file
from bennch.plot.io.config.models import UserConfig, ViewsConfig


def resolver(repository=None, plots_dirs=None):
    """Return the default resolver for the given repository."""
    return PlotResolver(default_sources(UserConfig(views=ViewsConfig(repository=repository)), plots_dirs))


def test_builtin_scaling_auto():
    """The scaling plots are found in the builtin layer without any config."""
    res = resolver()
    for name, cls in [("thread-scaling", "Thread"), ("task-scaling", "Task"), ("node-scaling", "Node")]:
        entry = res.find(name)
        assert entry.layer == BUILTIN
        assert entry.origin == "bennch.plot.builtins.scaling"
        assert entry.cls is not None and entry.cls.__name__ == f"{cls}ScalingPlot"
    assert [e.name for e in res.entries() if e.layer == BUILTIN] == [
        "docs-scaling",
        "node-scaling",
        "task-scaling",
        "thread-scaling",
        "simple",
    ]


def test_layer_order(tmp_path, write_plot):
    """local shadows repository shadows builtin."""
    repo = tmp_path / "repo"
    write_plot(repo / "repo_plot.py", "thread-scaling", cls="RepoScaling")
    write_plot(repo / "other.py", "only-repo")
    res = resolver(repository=repo)
    assert res.find("thread-scaling").layer == REPOSITORY
    assert res.find("only-repo").layer == REPOSITORY

    write_plot(Path("plots/local_plot.py"), "thread-scaling", cls="LocalScaling")
    res = resolver(repository=repo)
    entry = res.find("thread-scaling")
    assert entry.layer == LOCAL and entry.cls.__name__ == "LocalScaling"

    shadowed = [e for e in res.entries() if e.name == "thread-scaling" and e.shadowed_by]
    assert {e.layer for e in shadowed} == {REPOSITORY, BUILTIN}
    assert all(e.shadowed_by.startswith("local:") for e in shadowed)


def test_cwd_before_plots_subdir(write_plot):
    """In the local layer ./*.py wins over ./plots/*.py (duplicates marked)."""
    write_plot(Path("top.py"), "dup", cls="Top")
    write_plot(Path("plots/sub.py"), "dup", cls="Sub")
    res = resolver()
    assert res.find("dup").cls.__name__ == "Top"
    dups = [e for e in res.entries() if e.name == "dup"]
    assert [e.shadowed_by is None for e in dups] == [True, False]


def test_plots_dirs_replace_local_defaults(tmp_path, write_plot):
    """--plots-dir replaces ./ and ./plots."""
    write_plot(Path("plots/sub.py"), "in-default")
    write_plot(tmp_path / "custom" / "c.py", "in-custom")
    res = resolver(plots_dirs=[tmp_path / "custom"])
    assert "in-custom" in res.names()
    assert "in-default" not in res.names()


def test_scripts_without_definitions_are_not_executed(tmp_path):
    """Files that do not import bennch.plot are never imported."""
    marker = tmp_path / "executed"
    Path("script.py").write_text(f"open({str(marker)!r}, 'w').close()\nclass Foo:\n    name = 'foo'\n")
    res = resolver()
    assert res.entries()  # builtin entries are listed
    with pytest.raises(PlotNotFoundError):
        res.find("foo")
    assert not marker.exists()


def test_broken_files_are_reported(write_plot):
    """Syntax errors and import-time exceptions become error entries."""
    Path("syntax.py").write_text("from bennch.plot.view.definition import PlotDefinition\nclass (:\n")
    Path("raises.py").write_text("import bennch.plot\nclass A:\n    name = 'a'\nraise RuntimeError('boom')\n")
    Path("exits.py").write_text("import sys, bennch.plot\nclass B:\n    name = 'b'\nsys.exit(3)\n")
    write_plot(Path("good.py"), "good")
    res = resolver()
    errors = {e.name: e.error for e in res.entries() if e.error}
    assert set(errors) == {"syntax.py", "raises.py", "exits.py"}
    assert "boom" in errors["raises.py"]
    assert "exit(3)" in errors["exits.py"]
    assert res.find("good").cls is not None


def test_imported_definitions_are_not_registered_twice():
    """A user file importing a builtin plot does not re-register it."""
    Path("sub.py").write_text(
        "from bennch.plot.builtins.scaling import ThreadScalingPlot\n\n"
        "class Mine(ThreadScalingPlot):\n    name = 'mine'\n"
    )
    local = [e for e in resolver().entries() if e.layer == LOCAL]
    assert [e.name for e in local] == ["mine"]


def test_unknown_name_lists_known_plots():
    """The error message names the available plots."""
    with pytest.raises(PlotNotFoundError, match="thread-scaling"):
        resolver().find("does-not-exist")


def test_missing_repository_is_reported(tmp_path):
    """A configured but missing repository shows up as error entry."""
    entries = resolver(repository=tmp_path / "missing").entries()
    assert any(e.layer == REPOSITORY and e.error for e in entries)


def test_module_isolation(tmp_path, write_plot):
    """Equal file names in two layers get distinct modules, sys.path kept."""
    path_before = list(sys.path)
    repo = tmp_path / "repo"
    write_plot(repo / "json.py", "repo-json", cls="RepoJson")
    write_plot(Path("json.py"), "local-json", cls="LocalJson")
    res = resolver(repository=repo)
    local, remote = res.find("local-json"), res.find("repo-json")
    assert local.cls.__module__ != remote.cls.__module__
    assert sys.path == path_before
    import json  # pylint: disable=import-outside-toplevel

    assert hasattr(json, "dumps")


def test_scan_and_module_name(tmp_path):
    """The scan finds literal names; module names are identifiers."""
    path = tmp_path / "my-plot.py"
    path.write_text("import bennch.plot.view\nclass X:\n    name: str = 'x'\n")
    scan = scan_file(path)
    assert scan.candidate and scan.names == {"x"}
    assert module_name(path, LOCAL).isidentifier()


def test_file_source_loads_each_file_once(write_plot):
    """find() followed by entries() reuses the imported module."""
    write_plot(Path("once.py"), "once")
    source = FileSource.from_dirs(LOCAL, [Path(".")])
    first = source.find("once")
    assert first is not None and source.entries()[0].cls is first.cls


def test_broken_file_does_not_fall_through():
    """A broken local file naming a builtin plot is an error, no fallback."""
    Path("broken.py").write_text(
        "from bennch.plot.view.definition import PlotDefinition\n"
        "import does_not_exist\n"
        "class Broken(PlotDefinition):\n    name = 'thread-scaling'\n"
    )
    with pytest.raises(PlotLoadError, match="broken.py"):
        resolver().find("thread-scaling")


def test_names_only_from_candidates():
    """Literal names in files that are never imported are not advertised."""
    Path("script.py").write_text("class Foo:\n    name = 'foo'\n")
    assert "foo" not in resolver().names()


def test_syntax_error_file_naming_plot_is_reported():
    """A local file with a syntax error that names the plot blocks fallback."""
    Path("typo.py").write_text(
        "from bennch.plot.view.definition import PlotDefinition\n"
        "class Mine(PlotDefinition):\n    name = 'thread-scaling'\n    def (:\n"
    )
    with pytest.raises(PlotLoadError, match="typo.py"):
        resolver().find("thread-scaling")
    assert resolver().find("task-scaling").layer == BUILTIN  # unrelated names


def test_inherited_name_is_not_registered():
    """Only classes setting ``name`` themselves are plot definitions."""
    Path("sub.py").write_text(
        "from bennch.plot.builtins.scaling import ThreadScalingPlot\n\n"
        "class Helper(ThreadScalingPlot):\n    x_label = 'Foo'\n"
    )
    assert not [e for e in resolver().entries() if e.layer == LOCAL]
