"""Old path of `card-straightener title` (src/card_straightener/cli/title.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["title", *sys.argv[1:]]))
