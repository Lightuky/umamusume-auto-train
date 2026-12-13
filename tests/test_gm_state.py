import os
import tempfile
import unittest
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
  sys.path.insert(0, ROOT)

from scenarios.gm_state import (
  GMRunState,
  _same_career,
  goddess_skill_choice_index,
  pick_goddess_skill_color,
)
from scenarios.gm_calendar import finale_turn, is_finale, normalize_year_label


class TestGmRunState(unittest.TestCase):
  def test_goddess_skill_order_is_darley_byerley_godolphin(self):
    # Y5 / R3 / B2 → pick yellow (Byerley, 2nd choice)
    levels = {"red": 3, "blue": 2, "yellow": 5}
    self.assertEqual(pick_goddess_skill_color(levels), "yellow")
    self.assertEqual(goddess_skill_choice_index(levels), 2)

  def test_goddess_skill_prefers_red_when_tied_at_4plus(self):
    levels = {"red": 4, "blue": 4, "yellow": 4}
    self.assertEqual(pick_goddess_skill_color(levels), "red")
    self.assertEqual(goddess_skill_choice_index(levels), 1)

  def test_persist_roundtrip(self):
    state = GMRunState()
    state.bursts_by_color = {"red": 3, "blue": 2, "yellow": 5}
    state.dates_done = 3
    state.first_ancestors_click = True
    state.finale_turns_seen = 2
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
      import scenarios.gm_state as mod
      old = mod.GM_RUN_STATE_PATH
      mod.GM_RUN_STATE_PATH = path
      state.save("Finale Underway")
      other = GMRunState()
      self.assertTrue(other.load_if_compatible("Finale Underway"))
      self.assertEqual(other.goddess_levels()["yellow"], 5)
      self.assertEqual(other.dates_done, 3)
      self.assertTrue(other.first_ancestors_click)
      mod.GM_RUN_STATE_PATH = old
    finally:
      os.remove(path)

  def test_same_career_rejects_new_junior_after_finale_save(self):
    self.assertFalse(_same_career("Finale Underway", "Junior Year Pre-Debut"))
    self.assertTrue(_same_career("Senior Year Late Dec", "Finale Underway"))

  def test_finale_turns_remaining_maps_to_training_index(self):
    self.assertTrue(is_finale("GM Underway"))
    self.assertEqual(normalize_year_label("GM Underway"), "Finale Underway")
    self.assertEqual(normalize_year_label("Junior Year Late Ayg"), "Junior Year Late Aug")
    payload = {"year": "Finale Underway", "turn": 5, "gm": {"run": {}}}
    self.assertEqual(finale_turn(payload), 1)
    payload["turn"] = 1
    self.assertEqual(finale_turn(payload), 5)
    payload["turn"] = "Race Day"
    self.assertEqual(finale_turn(payload), "final_race")


if __name__ == "__main__":
  unittest.main()
