"""Allow running KARM with ``python -m karm``."""

import sys

from karm.cli import main

if __name__ == "__main__":
    sys.exit(main())
