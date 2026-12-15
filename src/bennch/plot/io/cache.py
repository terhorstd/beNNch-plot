"Local caching for objects serializing to JSON."

import json
import logging
from hashlib import md5
from pathlib import Path
from typing import Any

import git
from pydantic import BaseModel

from bennch.plot.config import XDG
from bennch.plot.io import yaml
from bennch.plot.models import UuidSet

log = logging.getLogger(__name__)


def cache_key(obj: BaseModel) -> str:
    """
    Return a unique identifier for this object.

    Currently this is the MD5 sum of the string of the JSON encoded
    serialization of this object.
    """
    log.debug("String for key calculation: %s", obj.model_dump_json().encode())
    return md5(obj.model_dump_json().encode()).hexdigest()


CACHE_DESCRIPTION = """
# BeNNch-plot SetCache Repository

The referenced UuidSets of bennch-plot are cached here. The layout is defined
in the `SetCache` class. Generally files are expected to be
write-once-read-many (WORM). Any plot with UuidSet.key annotation must have the
key findable in the repository.

The Cache class has written caches in different versions.

## v1.0-md5

This layout stores UuidSets by their MD5 sum of the JSON representation of the
sorted sets of UUID strings. Files are extended with `.yaml` extension and
stored flatly in the direcotry of the layout.

The format is can be loaded with Python standard library `json.load()` and
consistency can be checked with standard `md5sum` on the command-line.

### Note
If file numbers become large, this folder will take a lot of resources to
index. Possible extension (with different version number) could be a subfolders
with initial digits, growing only with slower rates.

## v2.0-md5

Same as v1.0, but with two levels of directories named as the first and
second pair of hex digits, e.g. "76/c1/76c117119c1a7efc99c4485f7b4962ec".
"""


class Cache:
    """
    Manage a ValueCache storage repository.

    Note that none of the methods is allowed to leak a pathname to the calling
    context. This class may well be re-implemented as database or by other
    means!

    Note that the returned handles are of type `str`. The implementation
    details of the handle are irrelevant here and *must not* matter. Do not
    make assumptions about the nature of the returned str-value. Treat it as
    opaque handle! The only definition of UuidSet keys is in the `UuidSet`
    class.

    To debug set
    `logging.getLogger("bennch.plot.io.cache").setLevel(logging.DEBUG)`.

    >>> cache = Cache()
    >>> key = cache_key(ValueCacheKey.model_validate(
    ...    {"uuid": uuid4(), "var": {"path": "foo.log", "parser":"cat"}}
    ... ))
    >>> write_data = {"text": "Hello world!", "answer": 42.0}
    >>> cache.save(write_data, key=key)
    >>> read_data = cache.load(key)
    >>> assert read_data == write_data
    >>> return read_data
    """

    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        name: str = "UnnamedCache",
        app_prefix: str = "bennch-plot/UNNAMED-CACHE",
        serialize=json.dumps,
        validate=json.loads,
        file_suffix=".json",
    ):
        """
        Configure the Cache object.

        The default values configure the cache to be JSON objects. Customize
        with appropriate serialize/validate callables and filename suffix.

        Arguments
        ---------
        name : str
            Human-readable identify (only used for logging)
        app_prefix : str
            Additional subdirectories used beneath the XDG standard
            directories.
        serialize : callable[Any, str]
            Function that serialized the object values stored in the cache.
        validate : callable[str, Any]
            Function that parses original objects back from cache content.
        """
        self._name = name
        self._serialize = serialize
        self._validate = validate
        self._file_suffix = file_suffix
        log.debug("%s", self._name)
        self._layout = "v2.0-md5"  # string used to identify internal cache layout
        self._path = XDG(app_prefix).data_home
        log.debug("BeNNch %s cache location: %s (exists: %s)", self._name, self._path, self._path.exists())
        if not (self._path / ".git").exists():
            log.debug("initializing git repository...")
            self.reinit()

    def reinit(self):
        "Initialize a new repository."
        log.debug("creating %s cache: %s (exists: %s)", self._name, self._path, self._path.exists())
        self._path.mkdir(parents=True, exist_ok=True)
        log.debug("(re-)initializing git repository…")
        git.Repo.init(self._path)

    def fsck(self) -> bool:
        """
        Check the files in current layout for consistency.

        Returns true if all files seem to be consistent.

        This is to be implemented by derived classes if more assertions are
        possible (e.g. in cases similar to content-addressed-storage where
        handle and content must be consistent).
        """
        log.warning("No checks defined for %s consistency!", self._name)
        return True

    def save(self, obj: type[BaseModel] | Any, key: BaseModel | str, overwrite: bool = False) -> str:
        """
        Add given object to the storage.

        Parameters
        ----------
        overwrite: bool
            re-write the given entry into the cache. This can help when
            on-disk format of cache-files changes, or file syntax became
            corrupted.

        Returns
        -------
        str: handle of stored entry.
        """
        if isinstance(key, BaseModel):
            handle = cache_key(key)
        elif isinstance(key, str):
            handle = key
        else:
            raise ValueError(
                f"Cannot store item in cache: invalid key type {type(key)}! Must be str or type[BaseModel]."
            )
        log.debug("adding object '%s' with handle %s", obj, handle)
        filename = self._path_to(handle)
        filename.parent.mkdir(parents=True, exist_ok=True)
        if filename.exists() and not overwrite:
            log.info("key already in storage.")
        else:
            if filename.exists():
                log.warning("overwriting existing entry in cache: %s", filename)
            with filename.open("w", encoding="utf8") as outfile:
                outfile.write(self._serialize(obj))
        return handle

    def load(self, key: BaseModel | str) -> Any:
        "Load a value from the cache."
        if isinstance(key, BaseModel):
            handle = cache_key(key)
        elif isinstance(key, str):
            handle = key
        else:
            raise ValueError(
                f"Cannot load item in cache: invalid key type {type(key)}! Must be str or type[BaseModel]."
            )
        filename = self._path_to(handle)
        log.debug("loading %s from %s", self._name, filename)
        try:
            with filename.open("r", encoding="utf8") as infile:
                return self._validate(infile.read())  # UuidSet.model_validate(yaml.load(infile))
        except FileNotFoundError as exc:
            raise KeyError("No cached entry found for given key.") from exc

    def __contains__(self, handle: str) -> bool:
        "Check if the given handle points to a known entry."
        return self._path_to(handle).exists()

    def near_match(self, handle: str) -> list[str]:
        """
        Return possible handles similar to the given handle.

        This method may be used to implement tab-completion, or selection of
        approximate handle names.
        """
        log.debug("Searching for enries with pattern %s", repr(handle))
        path = Path(str(self._path_to(handle).with_suffix("")) + "*")
        log.debug("  search pattern %s", repr(path))
        log.debug("  searching %s", path.parent)
        log.debug("  for %s", path.name)
        return list(self._handle_of(path) for path in path.parent.glob(path.name))

    def _path_to(self, handle: str) -> Path:
        "Return the correctly mapped path for the given handle."
        # For now hashes are just stored flat in a path, but this will change
        # as soon as the number of known entries increases and directories are
        # split up. Probably will also need some bad-char cleaning for
        # arbitrary handle strings.

        # when changing this definition, also fix the inverse method
        # _handle_of()!
        assert len(handle) > 4
        return self._path / self._layout / f"{handle[0:2]}" / f"{handle[2:4]}" / f"{handle}{self._file_suffix}"

    def _handle_of(self, path: Path) -> str:
        """
        Inverse of _path_to().

        >>> sc = Cache()
        >>> sc._handle_of(sc._path_to("asdf")) == "asdf"
        True
        """
        cache_root = self._path / self._layout
        if path.suffix != self._file_suffix:
            raise ValueError(f"Not a valid object path for {self._layout} layout: wrong suffix!")
        if cache_root != path.parent:
            raise ValueError(f"Not a valid object path for {self._layout} layout: not in cache_root!")
        if len(path.relative_to(self._path / self._layout).parents) != 3:
            raise ValueError(f"Invalid Path depth for {self._layout} layout!")
        if len(str(path.relative_to(self._path / self._layout))) != 47:
            raise ValueError(f"Invalid Path for {self._layout} layout!")
        # currently the handle is directly used as filename...
        return path.with_suffix("").name


class SetCache:
    """
    Manage a SetCache storage repository.

    Note that none of the methods is allowed to leak a pathname to the calling
    context. This class may well be re-implemented as database or by other
    means!

    Note that the returned handles are of type `str`. The implementation
    details of the handle are irrelevant here and *must not* matter. Do not
    make assumptions about the nature of the returned str-value. Treat it as
    opaque handle! The only definition of UuidSet keys is in the `UuidSet`
    class.
    """

    def __init__(self):
        log.debug("SetCache")
        self._layout = "v1.0-md5"  # string used to identify internal set schema
        self._path = XDG("bennch-plot/sets").data_home
        log.debug("BeNNch SetCache cache location: %s (exists: %s)", self._path, self._path.exists())
        if not (self._path / ".git").exists():
            self.reinit()

    def reinit(self):
        "Initialize a new repository."
        log.debug("creating SetCache cache: %s (exists: %s)", self._path, self._path.exists())
        self._path.mkdir(parents=True, exist_ok=True)
        log.debug("(re-)initializing git repository…")
        git.Repo.init(self._path)

    def fsck(self) -> bool:
        """
        Check the files in current layout for consistency.

        Returns true if all files seem to be consistent.
        """
        log.info("Checking local SetCache for consistency...")
        all_consistent = True
        for filename in (self._path / self._layout).glob("*"):
            this_bad = False
            handle = self._handle_of(filename)
            with filename.open("rb") as infile:
                checksum = md5(infile.read()).hexdigest()
            uset = self.load(handle)
            if uset.key != handle:
                log.error("The loaded uset is stored at the wrong handle!")
                this_bad = True
                all_consistent = False
            if checksum != handle:
                log.error("The file has a wrong checksum and may be corrupted!")
                this_bad = True
                all_consistent = False
            if this_bad:
                print(f"{handle}: FAILED")
            else:
                print(f"{handle}: OK")
        return all_consistent

    def save(self, uset: UuidSet, overwrite: bool = False) -> str:
        """
        Add given set to the storage.

        Parameters
        ----------
        overwrite: bool
            re-write the given set-file into the cache. This can help when
            on-disk format of cache-files changes, or file syntax became
            corrupted.

        Returns
        -------
        str: handle of stored set.
        """
        handle = uset.key
        log.debug("adding set %s with key %s", uset, handle)
        filename = self._path_to(handle)
        filename.parent.mkdir(parents=True, exist_ok=True)
        if filename.exists() and not overwrite:
            log.info("set already in storage.")
        else:
            if filename.exists():
                log.warning("overwriting existing set in cache: %s", filename)
            with filename.open("w", encoding="utf8") as outfile:
                # Align with UuidSet.key() to allow easy checking of file
                # consistency!
                log.debug("  writing %s", repr(uset.model_dump_json()))
                outfile.write(uset.model_dump_json())
        return handle

    def load(self, handle: str) -> UuidSet:
        "Load a UuidSet from the cache."
        filename = self._path_to(handle)
        log.debug("loading set from %s", filename)
        with filename.open("r", encoding="utf8") as infile:
            return UuidSet.model_validate(yaml.load(infile))  # actually the oposite of save()

    def __contains__(self, handle: str) -> bool:
        "Check if the given handle points to a known set."
        return self._path_to(handle).exists()

    def near_match(self, handle: str) -> list[str]:
        """
        Return possible sets similar to the given handle.

        This method may be used to implement tab-completion, or selection of
        approximate set names.
        """
        log.debug("Searching for sets with pattern %s", repr(handle))
        path = Path(str(self._path_to(handle).with_suffix("")) + "*")
        log.debug("  search pattern %s", repr(path))
        log.debug("  searching %s", path.parent)
        log.debug("  for %s", path.name)
        return list(self._handle_of(path) for path in path.parent.glob(path.name))

    def _path_to(self, handle: str) -> Path:
        "Return the correctly mapped path for the given handle."
        # For now hashes are just stored flat in a path, but this will change
        # as soon as the number of known sets increases and directories are
        # split up. Probably will also need some bad-char cleaning for
        # arbitrary handle strings.

        # when changing this definition, also fix the inverse method
        # _handle_of()!
        return self._path / self._layout / f"{handle}.yaml"

    def _handle_of(self, path: Path) -> str:
        """
        Inverse of _path_to().

        >>> sc = SetCache()
        >>> sc._handle_of(sc._path_to("asdf")) == "asdf"
        True
        """
        if (self._path / self._layout) != path.parent:
            raise ValueError(f"not a valid object path for {self._layout} layout!")

        # currently the handle is directly used as filename...
        return path.with_suffix("").name
