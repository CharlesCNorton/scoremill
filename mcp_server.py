#!/usr/bin/env python3
"""Repository-root shim delegating to scoremill.mcp_server."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scoremill import mcp_server as _m

if __name__ == "__main__":
    _m.main()
else:
    sys.modules[__name__] = _m
