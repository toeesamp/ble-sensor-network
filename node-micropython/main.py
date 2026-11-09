"""Runs after boot.py on every start: one wake cycle of the node.

MicroPython runs main.py from source, so the firmware is in node.py, which can
be precompiled. phases is imported first, so that the setup phase covers
loading node and the modules it imports.
"""

import phases  # noqa: F401  # isort: skip
import node  # noqa: F401
