"""The command `specmaker`."""

from __future__ import annotations

import sys

from ..setup.line import check_line
from ..util import die
from .parser import build


def main(argv: list[str] | None = None) -> int:
    for out in (sys.stdout, sys.stderr):        # Git allows file names that aren't UTF-8
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="backslashreplace")
    argv = sys.argv[1:] if argv is None else argv
    if "--" in argv:                            # a command rule matches `specmaker sign`, not `specmaker -- sign`
        die("leave out `--`: the command comes first, then its options")
    a = build().parse_args(argv)
    try:
        check_line(a.cmd, getattr(a, "root", None))
        return a.fn(a)
    except UnicodeDecodeError as e:
        die(f"{', '.join(getattr(e, '__notes__', [])) or 'a file'} is not UTF-8 text (byte {e.start}): save it as UTF-8, then run this again")
    except BrokenPipeError:
        raise
    except (OSError, RuntimeError) as e:            # a closed folder, or links in a circle
        if isinstance(e, RuntimeError) and "Symlink loop" not in str(e):
            raise
        die(f"a file can't be reached: {e}. Look at its permissions and links, then run this again")
