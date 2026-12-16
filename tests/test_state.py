"Tests for the project state file (state.yaml)."

from pathlib import Path

from click.testing import CliRunner

from bennch.plot.cli import cli
from bennch.plot.io import save_model
from bennch.plot.io.state import DEFAULT_STATE_FILENAME, load_state
from bennch.plot.io.state.models import State
from bennch.plot.io.uuids import EMPTY_SET_ID
from bennch.plot.models import UuidSet

CONFIG = "source: {host: h, path: p}  # my comment\nvars: {}\n"


def test_defaults_without_files():
    """No state.yaml and no bennch.yaml give the empty set."""
    assert load_state().current_set.setid == EMPTY_SET_ID


def test_empty_set_id_is_key_of_empty_set():
    """EMPTY_SET_ID matches the key of an empty UuidSet."""
    assert UuidSet().key == EMPTY_SET_ID


def test_round_trip():
    """save_model and load_state are inverse."""
    state = State.model_validate({"current_set": {"setid": "abc"}})
    save_model(state, DEFAULT_STATE_FILENAME)
    assert load_state() == state
    assert not Path("state.yaml.draft").exists()


def test_empty_state_file_gives_empty_set():
    """An empty state.yaml or one without setid selects the empty set."""
    Path("state.yaml").write_text("")
    assert load_state().current_set.setid == EMPTY_SET_ID
    Path("state.yaml").write_text("current_set: {}\n")
    assert load_state().current_set.setid == EMPTY_SET_ID


def test_current_set_in_config_is_ignored():
    """A leftover current_set in bennch.yaml is not used."""
    Path("bennch.yaml").write_text(CONFIG + "current_set:\n  setid: legacy\n")
    assert load_state().current_set.setid == EMPTY_SET_ID


def test_set_new_writes_state_not_config():
    """Changing the current set writes state.yaml, not bennch.yaml."""
    Path("bennch.yaml").write_text(CONFIG)
    result = CliRunner().invoke(cli, ["set", "new"], catch_exceptions=False)
    assert result.exit_code == 0, result.output
    assert Path("bennch.yaml").read_text() == CONFIG
    assert load_state().current_set.setid == EMPTY_SET_ID
    assert Path("state.yaml").is_file()


def test_read_only_commands_do_not_write_state():
    """`config show` and `set show` write neither config nor state."""
    Path("bennch.yaml").write_text(CONFIG)
    runner = CliRunner()
    assert runner.invoke(cli, ["config", "show"], catch_exceptions=False).exit_code == 0
    assert not Path("state.yaml").exists()

    assert runner.invoke(cli, ["set", "new"], catch_exceptions=False).exit_code == 0  # caches the empty set
    before = Path("state.yaml").stat().st_mtime_ns
    assert runner.invoke(cli, ["set", "show"], catch_exceptions=False).exit_code == 0
    assert Path("state.yaml").stat().st_mtime_ns == before
    assert Path("bennch.yaml").read_text() == CONFIG


def test_failed_command_does_not_write_state():
    """A command raising an exception leaves state.yaml unwritten."""
    Path("bennch.yaml").write_text(CONFIG)
    result = CliRunner().invoke(cli, ["set", "select", "no-such-set"])
    assert result.exit_code != 0
    assert not Path("state.yaml").exists()
