"I/O functions for interacting with data tarballs."

import logging
from shutil import which
from subprocess import PIPE, CalledProcessError, Popen, check_output
from typing import Any, Callable, Collection
from uuid import UUID

from rich.progress import Progress  # not sure this should be here...

from bennch.plot.io.cache import Cache
from bennch.plot.io.config.models import DataConfig, SourceConfig, VarConfig
from bennch.plot.io.tarball.models import ValueCacheKey
from bennch.plot.models import UuidSet

log = logging.getLogger(__name__)

cache = Cache("ValueCache", "bennch-plot/values")


def get_variable_value(uuid: UUID, var: VarConfig, source: SourceConfig, optional: bool = False) -> Any:
    """Extract a variable from the given simulation."""
    key = ValueCacheKey(uuid=uuid, var=var)
    try:
        value = cache.load(key)
        if value is None and optional is False:
            raise ValueError("Cached value is None.")
        return value
    except KeyError:
        log.debug("cache miss.")
    log.debug("Getting variable from %s with %s from %s", uuid, var.parser, var.path)
    tar = f"tar --wildcards --wildcards-match-slash -zxOf {uuid}.tgz '{var.path}'"
    cmd = [
        which("ssh") or "/usr/bin/ssh",
        source.host,
        f"cd {source.path}; {tar} | {var.parser}",
    ]
    log.debug("calling %s", cmd)
    value = check_output(cmd, encoding="utf8")
    if optional and not value.strip():
        log.debug("Optional variable at %s is empty for %s", var.path, uuid)
        cache.save(None, key)
        return None
    casts: dict[str, Callable[[str], Any]] = {
        "str": lambda x: x,
        "int": int,
        "float": float,
        "strip": lambda s: s.strip(),
        "list[int]": lambda s: [int(x) for x in s.split()],
        "list[float]": lambda s: [float(x) for x in s.split()],
    }
    try:
        value = casts[var.cast](value)
    except ValueError:
        print(f"FAILED: UUID={uuid}, value={value!r}, cast={var.cast}")
        cache.save(None, key)
        raise
    cache.save(value, key)
    return value


def get_variables(uuids: UuidSet, var_names: list[str], config: DataConfig, optional: Collection[str] = ()):
    """Get multiple variables from multiple uuids."""
    values = {}  # type: ignore[var-annotated]

    with Progress() as progress:
        uuid_task = progress.add_task("UUID", total=len(uuids))
        for uuid in uuids:
            log.info("Fetching variables for uuid %s…", uuid)
            values[uuid] = {}

            var_task = progress.add_task("  Variable", total=len(var_names))
            for var_name in var_names:
                log.info("  - %s…", var_name)
                try:
                    values[uuid][var_name] = get_variable_value(
                        uuid, config.vars[var_name], config.source, optional=var_name in optional
                    )
                except ValueError:
                    log.error("FAILED: UUID=%s, variable=%s", uuid, var_name)
                    raise
                log.info("  - %s…", var_name)
                progress.advance(var_task)
            progress.remove_task(var_task)
            progress.advance(uuid_task)

    return values


def list_files(uuid: UUID, pattern: str | None, source: SourceConfig) -> list[str]:
    "Get the list of files from given UUID."
    if pattern is None:
        pattern = "*"
    log.debug("Getting file list from %s with pattern %s from %s:%s", uuid, pattern, source.host, source.path)
    tar = f"tar --wildcards -tvzf {uuid}.tgz '{pattern}'"
    cmd = [
        which("ssh") or "/usr/bin/ssh",
        source.host,
        f"cd {source.path}; {tar}",
    ]
    log.debug("executing %s", str(cmd))
    with Popen(cmd, stdout=PIPE, stderr=PIPE, encoding="utf8") as tarlist:
        try:
            stdout, stderr = tarlist.communicate()
            if tarlist.returncode != 0:
                log.warning("Called process returned %s", tarlist.returncode)
            if stderr:
                log.warning("Called process produced stderr messages:\n%s", stderr)
            lines = [line for line in stdout.split("\n") if line.strip()]
            log.debug("got %d chars of stdout: %d lines", len(stdout), len(lines))
        except CalledProcessError:
            stdout, stderr = tarlist.communicate()
            log.error("tarlist has: %s", str(dir(tarlist)))
            # note that the which() may return bytes, hence the '!r'
            log.error("Calling %s failed:\n%s", tarlist.args, stderr)
            raise
    return lines
