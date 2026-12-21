"""Old path of `card-straightener models` (src/card_straightener/cli/models.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["models", *sys.argv[1:]]))
