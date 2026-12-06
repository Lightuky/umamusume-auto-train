import unittest
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
  sys.path.insert(0, ROOT)

from scenarios.gm_tree import (
  projected_burst_color,
  target_probability,
  probability_delta_for_fragment,
  filled_colors,
)


def table_from_colors(colors):
  out = []
  for c in colors:
    if c is None:
      out.append({"filled": False, "color": None, "type": None})
    else:
      out.append({"filled": True, "color": c, "type": "spd"})
  while len(out) < 8:
    out.append({"filled": False, "color": None, "type": None})
  return out


class TestGmTree(unittest.TestCase):
  def test_same_slot1_and_slot5(self):
    table = table_from_colors(["blue", "red", "red", "red", "blue", "yellow", "yellow", "yellow"])
    self.assertEqual(projected_burst_color(table), "blue")

  def test_gametora_example_yellow_vs_blue(self):
    # Slot1 yellow, slot5 blue; yellow has 2, blue has 1 among candidates → yellow
    # Remaining reds don't count when not a candidate.
    table = table_from_colors(["yellow", "red", "red", "red", "blue", "red", "red", "yellow"])
    self.assertEqual(projected_burst_color(table), "yellow")

  def test_majority_of_candidates(self):
    table = table_from_colors(["red", "blue", "blue", "blue", "yellow", "yellow", "yellow", "yellow"])
    # candidates red vs yellow; yellow has 4, red has 1
    self.assertEqual(projected_burst_color(table), "yellow")

  def test_tie_unknown(self):
    # candidates red vs yellow, one fragment each → coin-flip / unknown
    table = table_from_colors(["red", "blue", "blue", "blue", "yellow", "blue", "blue", "blue"])
    self.assertEqual(projected_burst_color(table), "unknown")

  def test_partial_uses_available_anchors(self):
    table = table_from_colors(["blue", None, None, None, None, None, None, None])
    self.assertEqual(projected_burst_color(table), "blue")

  def test_target_probability_full_table(self):
    table = table_from_colors(["blue"] * 8)
    self.assertEqual(target_probability(table, "blue"), 1.0)
    self.assertEqual(target_probability(table, "red"), 0.0)

  def test_probability_delta_slot1(self):
    empty = table_from_colors([None] * 8)
    d_blue = probability_delta_for_fragment(empty, "blue", "blue")
    d_red = probability_delta_for_fragment(empty, "red", "blue")
    self.assertGreater(d_blue, d_red)

  def test_filled_colors_len(self):
    self.assertEqual(len(filled_colors([])), 8)


if __name__ == "__main__":
  unittest.main()
