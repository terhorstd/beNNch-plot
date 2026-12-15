"UUID import/export functions."

import logging
import re
from shutil import which
from subprocess import PIPE, Popen, check_output
from uuid import UUID

from bennch.plot.io.config.models import SourceConfig
from bennch.plot.models import UuidSet

log = logging.getLogger(__name__)

EMPTY_SET_ID = "d751713988987e9331980363e24189ce"  # key (md5) of the empty UuidSet

uuid_re = re.compile(r"[0-9a-f]{8}-([0-9a-f]{4}-){3}[0-9a-f]{12}")


def import_uuids(text: str) -> UuidSet:
    """
    Extract all UUIDs from a given text via regex.

    Returns a UuidSet with all UUIDs found in text.
    """
    return UuidSet(frozenset(UUID(match.group()) for match in uuid_re.finditer(text)))


def export_uuids(uset: UuidSet) -> str:
    """
    Serialize a UUID set as one UUID per line.

    The order is inherited from ``UuidSet``'s Pydantic serializer.
    """
    return "".join(f"{uuid}\n" for uuid in uset.model_dump())


def export_uuid_set(uset: UuidSet, source: SourceConfig) -> None:
    """
    Write a UUID map to the shared datadump location.

    Currently hardcoded into the configured datadump.
    """
    setid = uset.key
    cmd = [
        which("ssh") or "/usr/bin/ssh",
        source.host,
        (f"cd {source.path} && " f"mkdir {setid} && " f"cat > {setid}/uuidmap.txt"),
    ]
    with Popen(
        cmd,
        stdin=PIPE,
        stdout=PIPE,
        stderr=PIPE,
        encoding="utf8",
    ) as process:
        _, stderr = process.communicate(input=export_uuids(uset))
        if process.returncode != 0:
            raise RuntimeError(stderr)


def import_uuid_set(setid: str, source: SourceConfig) -> str:
    """
    Get the uuidmap of a set from the remote cluster.

    Currently hardcoded into the configured datadump.
    """
    cmd = [
        which("ssh") or "/usr/bin/ssh",
        source.host,
        f"cd {source.path} && cat {setid}/uuidmap.txt",
    ]
    return check_output(cmd, encoding="utf8")
