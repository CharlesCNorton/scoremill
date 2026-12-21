#!/usr/bin/env python3
"""Repository-root shim delegating to scoremill.jukebox."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scoremill import jukebox as _m

if __name__ == "__main__":
    sys.exit(_m.main())
else:
    sys.modules[__name__] = _m
