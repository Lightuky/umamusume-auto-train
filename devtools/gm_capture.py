"""Dump timestamped Grand Masters screenshots for template calibration.

Usage (from repo root, with the game window visible):
  python -m devtools.gm_capture
  python -m devtools.gm_capture --label lobby
  python -m devtools.gm_capture --label insight_tree --count 5 --interval 1.5

Screenshots are written to devtools/gm_captures/.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
  sys.path.insert(0, ROOT)

OUT_DIR = os.path.join(ROOT, "devtools", "gm_captures")

CAPTURE_HINTS = [
  "lobby_empty_tree",
  "lobby_partial_tree",
  "lobby_full_wisdom_ready",
  "insight_tree_open",
  "training_screen",
  "ancestors_passion",
  "ancestors_date_list",
  "year_end_race",
  "finale_turn",
  "goddess_skill_choice",
  "details_banner",
]


def parse_args():
  parser = argparse.ArgumentParser(description="Capture GM calibration screenshots")
  parser.add_argument("--label", default="capture", help="Filename label prefix")
  parser.add_argument("--count", type=int, default=1, help="Number of screenshots")
  parser.add_argument("--interval", type=float, default=1.0, help="Seconds between captures")
  parser.add_argument("--list-hints", action="store_true", help="Print suggested capture labels")
  return parser.parse_args()


def main():
  args = parse_args()
  if args.list_hints:
    print("Suggested --label values:")
    for hint in CAPTURE_HINTS:
      print(f"  {hint}")
    return

  os.makedirs(OUT_DIR, exist_ok=True)

  # Import after path setup so constants / device wrappers resolve.
  import utils.constants as constants
  import utils.device_action_wrapper as device_action
  import cv2

  print(f"Saving to {OUT_DIR}")
  print(f"Game window bbox: {constants.GAME_WINDOW_BBOX}")
  print("Suggested labels:", ", ".join(CAPTURE_HINTS))

  for i in range(args.count):
    device_action.flush_screenshot_cache()
    shot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(OUT_DIR, f"{args.label}_{stamp}_{i+1}.png")
    cv2.imwrite(path, shot)
    print(f"Wrote {path} shape={getattr(shot, 'shape', None)}")
    if i + 1 < args.count:
      time.sleep(args.interval)


if __name__ == "__main__":
  main()
