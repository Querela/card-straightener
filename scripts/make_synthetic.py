"""Old path of `card-straightener synth` (src/card_straightener/cli/synth.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["synth", *sys.argv[1:]]))
