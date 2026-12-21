"""Old path of `card-straightener find-images` (src/card_straightener/cli/find_images.py); same options."""

import sys

from card_straightener.cli import main

sys.exit(main(["find-images", *sys.argv[1:]]))
