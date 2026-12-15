"IO models for the value extraction from taballs."

import logging
from uuid import UUID

from pydantic import BaseModel

from bennch.plot.io.config.models import VarConfig

log = logging.getLogger(__name__)


class ValueCacheKey(BaseModel):
    """
    Model for generating cache keys.

    Use this class to find the cached value for a given variable of a run. The
    variable is defined by its config, the run by its UUID. Use the
    ``cache_key()`` function on this object.
    """

    uuid: UUID
    var: VarConfig
