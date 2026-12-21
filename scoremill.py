#!/usr/bin/env python3
"""Repository-root CLI shim delegating to the scoremill package."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoremill as _m

if __name__ == "__main__":
    _m.main()
else:
    sys.modules[__name__] = _m
