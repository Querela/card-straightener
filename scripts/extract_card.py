"""Old path of `card-straightener extract` (src/card_straightener/cli/extract.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["extract", *sys.argv[1:]]))
