"""Messages here have arrows and accents. Windows pipes print in cp1252 unless they are told otherwise."""

import io
import sys

for _out in (sys.stdout, sys.stderr):
    if isinstance(_out, io.TextIOWrapper):
        _out.reconfigure(encoding="utf-8", errors="replace")
