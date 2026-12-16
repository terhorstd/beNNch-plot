"Tests for loading plot definitions from the ordered plot sources."

import sys
from pathlib import Path

import pytest

from bennch.plot.io.classes import (
    BUILTIN_PACKAGE,
    FileSource,
    PlotLoadError,
    PlotNotFoundError,
    PlotResolver,
    default_sources,
)
from bennch.plot.io.classes.files import module_name, scan_file
from bennch.plot.io.config.models import Config, UserConfig

BUILTIN = BUILTIN_PACKAGE


def resolver(views=(), user_views=(), plots_dirs=None):
    """Return the resolver for the given project and user plot sources."""
    project, user = Config(views=list(views)), UserConfig(views=list(user_views))
    return PlotResolver(default_sources(project, user, plots_dirs))


def repository(path):
    """Return a user plot source for the directory ``path``."""
    return [{"path": str(path)}]


def test_builtin_scaling_auto():
    """The scaling plots are found in the builtins without any config."""
    res = resolver()
    for name, cls in [("thread-scaling", "Thread"), ("task-scaling", "Task"), ("node-scaling", "Node")]:
        entry = res.find(name)
        assert entry.source == BUILTIN
        assert entry.origin == "bennch.plot.builtins.scaling"
        assert entry.cls is not None and entry.cls.__name__ == f"{cls}ScalingPlot"
    assert [e.name for e in res.entries() if e.source == BUILTIN] == [
        "docs-scaling",
        "node-scaling",
        "task-scaling",
        "thread-scaling",
        "simple",
    ]


def test_source_order(tmp_path, write_plot):
    """Project sources shadow user sources shadow the builtins."""
    repo = tmp_path / "repo"
    write_plot(repo / "repo_plot.py", cls="ThreadScalingPlot")
    write_plot(repo / "other.py", cls="OnlyRepoPlot")
    res = resolver(user_views=repository(repo))
    assert res.find("thread-scaling").source == str(repo)
    assert res.find("only-repo").source == str(repo)

    write_plot(Path("plots/local_plot.py"), cls="ThreadScalingPlot")
    res = resolver(user_views=repository(repo))
    entry = res.find("thread-scaling")
    assert entry.source == "plots" and entry.origin.endswith("local_plot.py")

    shadowed = [e for e in res.entries() if e.name == "thread-scaling" and e.shadowed_by]
    assert {e.source for e in shadowed} == {str(repo), BUILTIN}
    assert all(e.shadowed_by.endswith("local_plot.py") for e in shadowed)


def test_cwd_before_plots_subdir(write_plot):
    """By default ./ and ./plots are two sources; ./ wins."""
    write_plot(Path("top.py"), cls="DupPlot")
    write_plot(Path("plots/sub.py"), cls="DupPlot")
    res = resolver()
    assert res.find("dup").origin == "top.py"
    dups = [e for e in res.entries() if e.name == "dup"]
    assert [e.shadowed_by for e in dups] == [None, "top.py"]


def test_same_name_twice_in_one_source_is_ambiguous(write_plot):
    """Two plots of one source with the same name are an error."""
    write_plot(Path("a.py"), cls="DupPlot")
    write_plot(Path("b.py"), cls="DupPlot")
    res = resolver()
    with pytest.raises(PlotLoadError, match="defined more than once"):
        res.find("dup")
    dups = [e for e in res.entries() if e.name == "dup"]
    assert len(dups) == 2 and all(e.error and e.cls is None for e in dups)


def test_project_sources_replace_the_default(write_plot):
    """With views in bennch.yaml, ./ and ./plots are not scanned."""
    write_plot(Path("top.py"), cls="TopPlot")
    write_plot(Path("mine/m.py"), cls="MinePlot")
    res = resolver(views=[{"path": "mine"}])
    assert "mine" in res.names() and "top" not in res.names()


def test_module_source(tmp_path, monkeypatch, write_plot):
    """An importable package is a source with all public submodules."""
    write_plot(tmp_path / "pkgs" / "myplots" / "fancy.py", cls="FancyPlot")
    (tmp_path / "pkgs" / "myplots" / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path / "pkgs"))
    entry = resolver(views=[{"module": "myplots"}]).find("fancy")
    assert entry.source == "myplots" and entry.origin == "myplots.fancy"


def test_missing_module_source_is_reported():
    """A module source that cannot be imported is an error, not skipped."""
    res = resolver(views=[{"module": "no_such_plot_package"}])
    with pytest.raises(PlotLoadError, match="no_such_plot_package"):
        res.find("thread-scaling")
    assert any(e.source == "no_such_plot_package" and e.error for e in res.entries())


def test_plots_dirs_replace_local_defaults(tmp_path, write_plot):
    """--plots-dir replaces ./ and ./plots."""
    write_plot(Path("plots/sub.py"), cls="InDefaultPlot")
    write_plot(tmp_path / "custom" / "c.py", cls="InCustomPlot")
    res = resolver(plots_dirs=[tmp_path / "custom"])
    assert "in-custom" in res.names()
    assert "in-default" not in res.names()


def test_scripts_without_definitions_are_not_executed(tmp_path):
    """Files that do not import bennch.plot are never imported."""
    marker = tmp_path / "executed"
    Path("script.py").write_text(f"open({str(marker)!r}, 'w').close()\nclass Foo:\n    pass\n")
    res = resolver()
    assert res.entries()  # builtin entries are listed
    with pytest.raises(PlotNotFoundError):
        res.find("foo")
    assert not marker.exists()


def test_broken_files_are_reported(write_plot):
    """Syntax errors and import-time exceptions become error entries."""
    Path("syntax.py").write_text("from bennch.plot.view.definition import PlotDefinition\nclass (:\n")
    Path("raises.py").write_text("import bennch.plot\nclass A:\n    pass\nraise RuntimeError('boom')\n")
    Path("exits.py").write_text("import sys, bennch.plot\nclass B:\n    pass\nsys.exit(3)\n")
    write_plot(Path("good.py"), cls="GoodPlot")
    res = resolver()
    errors = {e.name: e.error for e in res.entries() if e.error}
    assert set(errors) == {"syntax.py", "raises.py", "exits.py"}
    assert "boom" in errors["raises.py"]
    assert "exit(3)" in errors["exits.py"]
    assert res.find("good").cls is not None


def test_imported_definitions_are_not_registered_twice():
    """A user file importing a builtin plot does not re-register it."""
    Path("sub.py").write_text(
        "from bennch.plot.builtins.scaling import ThreadScalingPlot\n\nclass Mine(ThreadScalingPlot):\n    pass\n"
    )
    local = [e for e in resolver().entries() if e.source == "."]
    assert [e.name for e in local] == ["mine"]


def test_unknown_name_lists_known_plots():
    """The error message names the available plots."""
    with pytest.raises(PlotNotFoundError, match="thread-scaling"):
        resolver().find("does-not-exist")


def test_missing_directory_is_reported(tmp_path):
    """A configured but missing directory shows up as error entry."""
    entries = resolver(user_views=repository(tmp_path / "missing")).entries()
    assert any(e.source == str(tmp_path / "missing") and e.error for e in entries)


def test_module_isolation(tmp_path, write_plot):
    """Equal file names in two sources get distinct modules, sys.path kept."""
    path_before = list(sys.path)
    repo = tmp_path / "repo"
    write_plot(repo / "json.py", cls="RepoJsonPlot")
    write_plot(Path("json.py"), cls="LocalJsonPlot")
    res = resolver(user_views=repository(repo))
    local, remote = res.find("local-json"), res.find("repo-json")
    assert local.cls.__module__ != remote.cls.__module__
    assert sys.path == path_before
    import json  # pylint: disable=import-outside-toplevel

    assert hasattr(json, "dumps")


def test_scan_and_module_name(tmp_path):
    """The scan names non-abstract classes; module names are identifiers."""
    path = tmp_path / "my-plot.py"
    path.write_text("import bennch.plot.view\nclass XPlot:\n    pass\nclass Base(P, abstract=True):\n    pass\n")
    scan = scan_file(path)
    assert scan.candidate and scan.names == {"x"}
    assert module_name(path).isidentifier()


def test_file_source_loads_each_file_once(write_plot):
    """find() followed by entries() reuses the imported module."""
    write_plot(Path("once.py"), cls="OncePlot")
    source = FileSource.from_dir(".", Path("."))
    first = source.find("once")
    assert first is not None and source.entries()[0].cls is first.cls


def test_broken_file_does_not_fall_through():
    """A broken local file naming a builtin plot is an error, no fallback."""
    Path("broken.py").write_text(
        "from bennch.plot.view.definition import PlotDefinition\n"
        "import does_not_exist\n"
        "class ThreadScalingPlot(PlotDefinition):\n    pass\n"
    )
    with pytest.raises(PlotLoadError, match="broken.py"):
        resolver().find("thread-scaling")


def test_names_only_from_candidates():
    """Classes in files that are never imported are not advertised."""
    Path("script.py").write_text("class Foo:\n    pass\n")
    assert "foo" not in resolver().names()


def test_syntax_error_file_naming_plot_is_reported():
    """A local file with a syntax error that names the plot blocks fallback."""
    Path("typo.py").write_text(
        "from bennch.plot.view.definition import PlotDefinition\n"
        "class ThreadScalingPlot(PlotDefinition):\n    def (:\n"
    )
    with pytest.raises(PlotLoadError, match="typo.py"):
        resolver().find("thread-scaling")
    assert resolver().find("task-scaling").source == BUILTIN  # unrelated names


def test_subclasses_are_plots_abstract_bases_not():
    """Every subclass is a plot; ``abstract=True`` marks one class only."""
    Path("sub.py").write_text(
        "from bennch.plot.builtins.scaling import ThreadScalingPlot\n\n"
        "class Base(ThreadScalingPlot, abstract=True):\n    x_label = 'Foo'\n\n"
        "class FooScalingPlot(Base):\n    pass\n"
    )
    assert [e.name for e in resolver().entries() if e.source == "."] == ["foo-scaling"]
    assert resolver().find("foo-scaling").cls.x_label == "Foo"
