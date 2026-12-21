"""Old path of `card-straightener picker` (src/card_straightener/cli/picker.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["picker", *sys.argv[1:]]))
