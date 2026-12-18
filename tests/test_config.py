"Tests for the per-user configuration and its plot sources."

import pytest

from bennch.plot.io.config import load_user_config, user_config_path, user_view_sources


def write_user_config(text):
    """Write the per-user config file."""
    path = user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text(text)


def test_missing_and_empty_file_give_defaults():
    """No file or an empty file means no user plot sources."""
    assert not load_user_config().views
    write_user_config("")
    assert not load_user_config().views


def test_views_list_from_file():
    """`views` is a list of path and module sources."""
    write_user_config("views:\n  - path: ~/lab/plots\n  - module: myplots\n")
    views = load_user_config().views
    assert [v.label for v in views] == ["~/lab/plots", "myplots"]


def test_repository_form_is_rejected():
    """The former `views: {repository: DIR}` form is no longer read."""
    write_user_config("views:\n  repository: /from/file\n")
    with pytest.raises(ValueError, match="invalid user config"):
        load_user_config()


def test_environment_replaces_file(monkeypatch):
    """$BENNCH_PLOT_VIEWS_PATH replaces the sources of the user config."""
    write_user_config("views:\n  - path: /from/file\n")
    monkeypatch.setenv("BENNCH_PLOT_VIEWS_PATH", "/a:/b")
    sources, origin = user_view_sources(load_user_config())
    assert [s.label for s in sources] == ["/a", "/b"] and origin == "$BENNCH_PLOT_VIEWS_PATH"


@pytest.mark.parametrize("text", ["- a list\n", "views: 3\n", "views:\n  repositry: /typo\n"])
def test_invalid_user_config_names_the_file(text):
    """Malformed user configs raise an error naming the file."""
    write_user_config(text)
    with pytest.raises(ValueError, match="invalid user config .*config.yaml"):
        load_user_config()
