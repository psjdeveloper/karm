"""KARM entry point.

Kept for backwards compatibility and as the PyInstaller build target.
The real implementation lives in the ``karm`` package.
"""

import sys

from karm.cli import main

if __name__ == "__main__":
    sys.exit(main())
