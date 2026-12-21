"""Old path of `card-straightener bleed` (src/card_straightener/cli/bleed.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["bleed", *sys.argv[1:]]))
