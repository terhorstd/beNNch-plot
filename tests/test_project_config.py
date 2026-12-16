"Tests for the project file bennch.yaml and its setup commands (ADR 0003)."

from pathlib import Path

import pytest
from click.testing import CliRunner

from bennch.plot.cli import cli
from bennch.plot.io.config import load_config, load_project_config, load_user_config

DATA = "source:  # where the tarballs are\n  host: h\n  path: p\nvars:\n  x:\n    path: a\n    parser: cat\n"


def invoke(*args):
    """Run the CLI and return the result."""
    return CliRunner().invoke(cli, list(args))


def test_no_project_file_gives_defaults():
    """Without a project file there are no sources and no data source."""
    assert not load_project_config().views
    with pytest.raises(ValueError, match="no data `source`"):
        load_config()


def test_bennch_yaml_is_read():
    """bennch.yaml holds source, vars and views."""
    Path("bennch.yaml").write_text('version: "1.0"\n' + DATA + "views:\n  - path: mine\n")
    config = load_config()
    assert config.source.host == "h" and list(config.vars) == ["x"]
    assert [v.label for v in config.views] == ["mine"]


def test_legacy_config_yaml_is_read_with_warning():
    """Without bennch.yaml, config.yaml is read with a FutureWarning."""
    Path("config.yaml").write_text(DATA)
    with pytest.warns(FutureWarning, match="config migrate"):
        assert load_config().source.host == "h"


def test_bennch_yaml_wins_over_config_yaml(caplog):
    """If both exist, bennch.yaml is used, config.yaml reported ignored."""
    Path("config.yaml").write_text(DATA.replace("host: h", "host: old"))
    Path("bennch.yaml").write_text(DATA)
    assert load_config().source.host == "h"
    assert "config.yaml is ignored" in caplog.text


def test_unknown_version_is_rejected():
    """Files of an unknown format version fail with a clear message."""
    Path("bennch.yaml").write_text('version: "9.9"\n')
    with pytest.raises(ValueError, match="unsupported format version '9.9'"):
        load_project_config()


def test_migrate_keeps_comments_and_adds_version():
    """`config migrate` copies config.yaml with comments and adds a version."""
    Path("config.yaml").write_text(DATA)
    result = invoke("config", "migrate")
    assert result.exit_code == 0, result.output
    text = Path("bennch.yaml").read_text()
    assert text.startswith('version: "1.0"\n') and "# where the tarballs are" in text
    assert Path("config.yaml").read_text() == DATA
    assert invoke("config", "migrate").exit_code != 0  # bennch.yaml exists now


def test_migrate_keeps_long_strings_without_trailing_spaces():
    """Long plain strings keep their value, without trailing spaces."""
    parser = "grep -i x | sed -n 's/.*>\\([^<]*\\)<.*/\\1/p' | awk '{print $1/1000}' | sort | uniq -c | head"
    first, rest = parser.split(" | awk ")
    Path("config.yaml").write_text(f"vars:\n  x:\n    path: a\n    parser: {first}\n      | awk {rest}\n")
    assert invoke("config", "migrate").exit_code == 0
    assert load_project_config().vars["x"].parser == parser
    assert not [line for line in Path("bennch.yaml").read_text().splitlines() if line.endswith(" ")]


def test_add_path_creates_file_and_keeps_comments():
    """add-path creates bennch.yaml, later edits keep the user's comments."""
    Path("mine").mkdir()
    Path("other").mkdir()
    assert invoke("view", "add-path", "mine").exit_code == 0
    assert load_project_config().version == "1.0"
    Path("bennch.yaml").write_text(Path("bennch.yaml").read_text() + "# my note\n")
    result = invoke("view", "add-path", "other")
    assert result.exit_code == 0, result.output
    assert [v.label for v in load_project_config().views] == ["other", "mine"]
    Path("last").mkdir()
    assert invoke("view", "add-path", "--last", "last").exit_code == 0
    assert [v.label for v in load_project_config().views] == ["other", "mine", "last"]
    assert "# my note" in Path("bennch.yaml").read_text()


def test_add_path_refuses_duplicates_and_missing_dirs():
    """A source is listed once; the directory must exist."""
    Path("mine").mkdir()
    invoke("view", "add-path", "mine")
    assert "already a plot source" in invoke("view", "add-path", "mine").output
    assert invoke("view", "add-path", "missing").exit_code != 0


def test_setup_command_refuses_to_shadow_config_yaml():
    """add-path does not create bennch.yaml next to config.yaml."""
    Path("config.yaml").write_text(DATA)
    Path("mine").mkdir()
    result = invoke("view", "add-path", "mine")
    assert result.exit_code != 0 and "config migrate" in result.output
    assert not Path("bennch.yaml").exists()


def test_add_module_and_remove():
    """add-module checks the module is installed; remove deletes it."""
    assert "not installed" in invoke("view", "add-module", "no_such_plot_package").output
    assert invoke("view", "add-module", "bennch.plot.builtins").exit_code == 0
    assert [v.label for v in load_project_config().views] == ["bennch.plot.builtins"]
    assert invoke("view", "remove", "bennch.plot.builtins").exit_code == 0
    assert not load_project_config().views
    assert "not a plot source" in invoke("view", "remove", "nothing").output


@pytest.mark.parametrize("text", ["", "views:\n", "views: null\n"])
def test_add_path_to_empty_file_or_views(text):
    """An empty file or empty views get the source and a version."""
    Path("bennch.yaml").write_text(text)
    Path("mine").mkdir()
    result = invoke("view", "add-path", "mine")
    assert result.exit_code == 0, result.output
    config = load_project_config()
    assert [v.label for v in config.views] == ["mine"] and config.version == "1.0"


def test_non_mapping_file_is_a_clean_error():
    """A bennch.yaml that is not a mapping is reported, not a traceback."""
    Path("bennch.yaml").write_text("- a\n- b\n")
    Path("mine").mkdir()
    result = invoke("view", "add-path", "mine")
    assert result.exit_code == 1 and "must contain a mapping" in result.output


def test_missing_source_is_a_clean_error():
    """Commands that fetch data report a missing source as a message."""
    result = invoke("get", "list")
    assert result.exit_code == 1 and "no data `source` configured" in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


def test_sources_lists_lookup_order():
    """`view sources` shows the default sources and the builtins last."""
    result = invoke("view", "sources")
    assert result.exit_code == 0, result.output
    rows = [line for line in result.output.splitlines() if line.startswith("│")]
    assert [row.split("│")[3].strip() for row in rows] == ["./", "plots/", "bennch.plot.builtins"]


def test_source_cell_shows_resolved_directory_only_if_different(monkeypatch, tmp_path):
    """A source written with ~ or a variable shows where it resolves to."""
    from bennch.plot.cli.view import _source_cell  # pylint: disable=import-outside-toplevel
    from bennch.plot.io.classes import ConfiguredSource  # pylint: disable=import-outside-toplevel
    from bennch.plot.io.config.models import ModuleSource, PathSource  # pylint: disable=import-outside-toplevel

    monkeypatch.setenv("LAB", str(tmp_path))
    here = Path(".")
    assert _source_cell(ConfiguredSource(PathSource(path="$LAB"), here, "x")).plain == f"$LAB/ → {tmp_path}"
    assert _source_cell(ConfiguredSource(PathSource(path="mine"), here, "x")).plain == "mine/"
    assert _source_cell(ConfiguredSource(ModuleSource(module="m"), here, "x")).plain == "m"


def test_user_scope_writes_the_user_config(tmp_path):
    """--user changes the per-user config; relative paths become absolute."""
    from bennch.plot.io.config import user_config_path  # pylint: disable=import-outside-toplevel

    Path("mine").mkdir()
    result = invoke("view", "add-path", "--user", "mine")
    assert result.exit_code == 0, result.output
    assert not Path("bennch.yaml").exists()
    assert [v.label for v in load_user_config().views] == [str(Path("mine").absolute())]
    assert invoke("view", "remove", "--user", "mine").exit_code == 0  # matches the stored absolute path
    assert not load_user_config().views
    assert invoke("view", "add-module", "--user", "bennch.plot.builtins").exit_code == 0
    assert invoke("view", "remove", "--user", "bennch.plot.builtins").exit_code == 0
    assert "not a plot source in the user config" in invoke("view", "remove", "--user", "x").output
    assert user_config_path().is_file()


def test_configured_builtins_are_listed_once():
    """Builtins configured explicitly are not appended a second time."""
    assert invoke("view", "add-module", "bennch.plot.builtins").exit_code == 0
    rows = [line for line in invoke("view", "sources").output.splitlines() if "bennch.plot.builtins" in line]
    assert len(rows) == 1 and "bennch.yaml" in rows[0]


def test_user_config_origin_is_shown_below_home(monkeypatch, tmp_path):
    """The FROM column writes the home directory as ~."""
    from bennch.plot.cli.view import _home_as_tilde  # pylint: disable=import-outside-toplevel

    monkeypatch.setenv("HOME", str(tmp_path))
    assert _home_as_tilde(f"{tmp_path}/.config/bennch-plot/config.yaml") == "~/.config/bennch-plot/config.yaml"
    assert _home_as_tilde(f"{tmp_path}x/file") == f"{tmp_path}x/file"
    assert _home_as_tilde("bennch.yaml") == "bennch.yaml"


def test_manager_rereads_sources_after_a_change():
    """PlotSourceManager is the API behind the setup commands."""
    from bennch.plot.view.sources import PlotSourceManager, SourceError  # pylint: disable=import-outside-toplevel

    manager = PlotSourceManager()
    assert [s.label for s in manager.sources()][:2] == [".", "plots"]
    Path("mine").mkdir()
    manager.add_path("mine")
    assert [s.label for s in manager.sources()][0] == "mine"
    with pytest.raises(SourceError, match="already a plot source"):
        manager.add_path("mine")
    with pytest.raises(SourceError, match="does not exist"):
        manager.add_path("missing")
