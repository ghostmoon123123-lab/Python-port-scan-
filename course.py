#!/usr/bin/env python3
"""Start PyScan Lab.

    python3 course.py              open the course in your browser
    python3 course.py --help       options (port, workspace, no browser)

Standard library only: nothing to install.
"""
import sys

if sys.version_info < (3, 8):
    sys.exit("PyScan Lab needs Python 3.8 or newer. Check with: python3 --version")

from academy.server import main  # noqa: E402

if __name__ == "__main__":
    main()
