"""Old path of `card-straightener feedback` (src/card_straightener/cli/feedback.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["feedback", *sys.argv[1:]]))
