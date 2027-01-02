"""One thread for OpenBLAS in the scripts that run the pipeline on many photos. Import it before NumPy, which reads the setting when
it is loaded; processes that the script starts take it over.

With the default, a thread per core, the results are the same (tests/python/test_threads.py), but the threads mostly wait for each
other: a fifth of the processor time without them, and less time in all (plan 60). `--threads default` is for a complete check, as
users run with the default. A variable that is already set stays.
"""

from __future__ import annotations

import argparse
import os
import sys

NAME = "OPENBLAS_NUM_THREADS"


def wanted(argv: list[str]) -> str:
    """The value of --threads on the command line, read before argparse can."""
    for k, a in enumerate(argv):
        if a == "--threads" and k + 1 < len(argv):
            return argv[k + 1]
        if a.startswith("--threads="):
            return a.split("=", 1)[1]
    return ""


def add_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--threads", metavar="N", help="threads of OpenBLAS per process, or 'default' for one per core (default: 1)")


if "numpy" not in sys.modules:  # else it is too late, e.g. in a test that imports the script
    value = wanted(sys.argv[1:])
    if value != "default":
        if value:
            os.environ[NAME] = value
        os.environ.setdefault(NAME, "1")
