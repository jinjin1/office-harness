"""Entry point: ``python -m harness_verify <output> [--config ...]``."""

import sys

from .engine import main

if __name__ == "__main__":
    sys.exit(main())
