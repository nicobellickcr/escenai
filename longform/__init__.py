"""Long-form editing: paper edit resolver, A-roll assembly, sync, smoothing."""

import io
import sys

for _out in (sys.stdout, sys.stderr):  # a Windows pipe is cp1252: one arrow in a message ended the run
    if isinstance(_out, io.TextIOWrapper):
        _out.reconfigure(encoding="utf-8", errors="replace")
