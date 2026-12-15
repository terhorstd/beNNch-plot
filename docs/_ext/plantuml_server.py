"""
Render PlantUML through a PlantUML server, mimicking ``plantuml -pipe``.

``sphinxcontrib-plantuml`` calls its renderer as
``<command> -pipe -charset utf-8 -filename NAME [-tsvg|-teps|...]`` with the
diagram source on standard input and expects the image on standard output.
This script accepts the same arguments, so ``docs/conf.py`` can use it as the
``plantuml`` command when ``PLANTUML_SERVER`` is set::

    python plantuml_server.py https://www.plantuml.com/plantuml -pipe -tsvg \
        < diagram.puml > diagram.svg

Only the Python standard library is used.
"""

import sys
import urllib.error
import urllib.request
import zlib

_PLANTUML_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
_TIMEOUT_S = 60


def encode(text: str) -> str:
    """
    Encode diagram source in the PlantUML URL format.

    The source is compressed with raw deflate and written in PlantUML's own
    base64 variant (see https://plantuml.com/text-encoding).

    Parameters
    ----------
    text : str
        PlantUML diagram source.

    Returns
    -------
    str
        Encoded string to append to ``<server>/<format>/``.
    """
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = compressor.compress(text.encode("utf-8")) + compressor.flush()
    out: list[str] = []
    for i in range(0, len(data), 3):
        chunk = data[i : i + 3].ljust(3, b"\0")
        n = int.from_bytes(chunk, "big")
        out.extend(_PLANTUML_ALPHABET[(n >> shift) & 0x3F] for shift in (18, 12, 6, 0))
    return "".join(out)


def output_format(args: list[str]) -> str:
    """
    Get the image format from ``-t<format>`` arguments.

    Parameters
    ----------
    args : list of str
        Command line arguments after the server URL.

    Returns
    -------
    str
        Format name for the server URL; ``png`` if no ``-t`` option is
        given, as with the ``plantuml`` command. Options such as
        ``-tlatex:nopreamble`` are reduced to the format name.
    """
    fmt = "png"
    for arg in args:
        if arg.startswith("-t") and len(arg) > 2:
            fmt = arg[2:].split(":", 1)[0]
    return fmt


def main(argv: list[str]) -> int:
    """
    Read a diagram from stdin, render it on the server and write it to stdout.

    Parameters
    ----------
    argv : list of str
        ``[server_url, *plantuml_args]``.

    Returns
    -------
    int
        Process exit code.
    """
    if not argv:
        print("usage: plantuml_server.py SERVER_URL [plantuml args...] < diagram", file=sys.stderr)
        return 2
    server, args = argv[0].rstrip("/"), argv[1:]
    source = sys.stdin.read()
    if not source.lstrip().startswith("@start"):
        source = f"@startuml\n{source}\n@enduml\n"
    url = f"{server}/{output_format(args)}/{encode(source)}"
    request = urllib.request.Request(url, headers={"User-Agent": "sphinx-plantuml-server-wrapper"})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:
            sys.stdout.buffer.write(response.read())
    except urllib.error.HTTPError as err:
        # Syntax errors come back as HTTP 400 with details in headers.
        detail = err.headers.get("X-PlantUML-Diagram-Error")
        if detail:
            line = err.headers.get("X-PlantUML-Diagram-Error-Line", "?")
            print(f"PlantUML error in line {line}: {detail}", file=sys.stderr)
        else:
            print(f"PlantUML server returned HTTP {err.code} for {server}: {err.reason}", file=sys.stderr)
        return 1
    except urllib.error.URLError as err:
        print(f"Cannot reach PlantUML server {server}: {err.reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
