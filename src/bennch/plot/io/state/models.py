"Data models of the project state file (``state.yaml``)."

from pydantic import BaseModel, Field

from bennch.plot.io.uuids import EMPTY_SET_ID


class CurrentSet(BaseModel):
    "Currently active set of UUIDs."

    setid: str = Field(
        default=EMPTY_SET_ID,
        description="key of current UUIDset. Default is the hash of an empty set.",
    )


class State(BaseModel):
    "Format of ``state.yaml``."

    current_set: CurrentSet = Field(default_factory=CurrentSet)
