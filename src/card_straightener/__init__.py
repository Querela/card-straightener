"""Detect, rectify and analyse Pokemon cards in photos (OpenCV, on-device)."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = PROJECT_ROOT / ".models"
DATA_DIR = PROJECT_ROOT / "data"

# Physical card size in millimetres; the ratio drives detection and output size.
CARD_W_MM = 63.0
CARD_H_MM = 88.0
CARD_RATIO = CARD_W_MM / CARD_H_MM  # width / height, ~0.716
# Corner radius relative to card width (measured on official PNG alpha: ~11/245 px).
CORNER_RADIUS_RATIO = 0.047

__version__ = "0.27.0"
