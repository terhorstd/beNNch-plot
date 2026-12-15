"Tests for the per-user configuration."

from pathlib import Path

import pytest

from bennch.plot.io.config import load_user_config, user_config_path


def write_user_config(text):
    """Write the per-user config file."""
    path = user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text(text)


def test_missing_and_empty_file_give_defaults():
    """No file or an empty file means no repository."""
    assert load_user_config().views.repository is None
    write_user_config("")
    assert load_user_config().views.repository is None


def test_repository_from_file_is_expanded(monkeypatch):
    """~ and $VARS are expanded."""
    monkeypatch.setenv("HOME", "/home/someone")
    monkeypatch.setenv("LAB", "lab")
    write_user_config("views:\n  repository: ~/$LAB/plots\n")
    assert load_user_config().views.repository == Path("/home/someone/lab/plots")


def test_environment_overrides_file(monkeypatch):
    """BENNCH_PLOT_VIEWS_REPOSITORY takes precedence over the config file."""
    write_user_config("views:\n  repository: /from/file\n")
    monkeypatch.setenv("BENNCH_PLOT_VIEWS_REPOSITORY", "/from/env")
    assert load_user_config().views.repository == Path("/from/env")


def test_environment_without_file(monkeypatch):
    """The environment variable works without a config file."""
    monkeypatch.setenv("BENNCH_PLOT_VIEWS_REPOSITORY", "/from/env")
    assert load_user_config().views.repository == Path("/from/env")


@pytest.mark.parametrize("text", ["- a list\n", "views: 3\n", "views:\n  repositry: /typo\n"])
def test_invalid_user_config_names_the_file(text):
    """Malformed user configs raise an error naming the file."""
    write_user_config(text)
    with pytest.raises(ValueError, match="invalid user config .*config.yaml"):
        load_user_config()
