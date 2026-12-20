"""Keep status messages out of data piped to standard output.

File arguments typed :class:`cyclopts.types.StdioPath` read standard input or write standard
output when given ``-``, so commands can be chained in a pipeline::

    xmascards labels prepare - - < Geocoded_Addresses.csv | xmascards labels print - - | lp

A command that writes its output to standard output must send its status message to
standard error instead, or the message would corrupt the output. :func:`report` does that.
"""

import sys
from pathlib import Path

STDIO = "-"


def is_stdio(path: Path) -> bool:
    """Whether ``path`` is ``-``, meaning standard input or output."""
    return str(path) == STDIO


def describe(path: Path) -> str:
    """``path`` as a message names it: "standard output" for ``-``."""
    return "standard output" if is_stdio(path) else str(path)


def report(message: str, *outputs: Path) -> str | None:
    """Return ``message`` for the CLI to print, unless an output is standard output.

    Then the message goes to standard error, so it stays out of the piped data.
    """
    if any(is_stdio(output) for output in outputs):
        print(message, file=sys.stderr)
        return None
    return message
