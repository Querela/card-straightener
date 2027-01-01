"""The card-straightener command: one subcommand per tool.

  uv run card-straightener extract examples --debug
  uv run card-straightener webapp
  uv run card-straightener <command> --help

Each subcommand is a module in this package with its own argparse main().
"""

from __future__ import annotations

import importlib
import os
import sys

# subcommand: (module, one-line help)
COMMANDS = {
    "extract": ("extract", "detect cards in photos and write flat, rectified scans"),
    "webapp": ("webapp", "serve the web apps, with the Python code as their backend"),
    "bleed": ("bleed", "add a print bleed to flat card images"),
    "art": ("art", "cut the art out of flat card images"),
    "info": ("info", "tell what flat card images show: art window, border, icons, stamps"),
    "lineart": ("lineart", "turn flat card images into line art to colour in"),
    "title": ("title", "read title, HP, number and illustrator (needs the ocr extra and models)"),
    "models": ("models", "list or download the optional on-device models"),
    "feedback": ("feedback", "record and re-check feedback on results"),
    "synth": ("synth", "render synthetic photos with ground-truth corners"),
    "find-images": ("find_images", "find (and download) product images of listing pages"),
}


def usage() -> str:
    width = max(map(len, COMMANDS))
    rows = "\n".join(f"  {name:{width}}  {help_}" for name, (_, help_) in COMMANDS.items())
    return f"usage: card-straightener <command> [args]\n\ncommands:\n{rows}\n\n" \
           "Run card-straightener <command> --help for the options of a command."


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    if args[0] == "--version":
        from card_straightener import __version__
        print(__version__)
        return 0
    name, rest = args[0], args[1:]
    if name not in COMMANDS:
        print(f"card-straightener: unknown command {name!r}\n\n{usage()}", file=sys.stderr)
        return 2
    if os.environ.get("CS_DEVICE"):  # a mistyped one is an error before the work starts, not at the first model
        from card_straightener.models import device
        try:
            device()
        except ValueError as exc:
            print(f"card-straightener: {exc}", file=sys.stderr)
            return 2
    module = importlib.import_module(f"{__name__}.{COMMANDS[name][0]}")
    # the commands parse sys.argv; argparse takes the program name for --help from argv[0]
    sys.argv = [f"card-straightener {name}", *rest]
    return module.main() or 0
