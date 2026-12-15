"""
Working state of a project directory (``state.yaml``).

Unlike ``config.yaml``, which is only read, the state is changed by commands
such as ``bennch-plot set add`` and written back (with
:func:`bennch.plot.io.save_model`) when they succeed.
"""

import logging
from pathlib import Path

from bennch.plot.io import read_yaml
from bennch.plot.io.state.models import State

log = logging.getLogger(__name__)

DEFAULT_STATE_FILENAME = "state.yaml"


def load_state(filename: str | Path = DEFAULT_STATE_FILENAME) -> State:
    """
    Load the state from ``filename``.

    A missing or empty file gives the defaults, i.e. the empty set as
    current set.
    """
    path = Path(filename)
    if not path.is_file():
        log.debug("no state file %s, using defaults", path)
        return State()
    log.debug("loading state from %s", path)
    return State.model_validate(read_yaml(path) or {})
