import unittest
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
  sys.path.insert(0, ROOT)

from scenarios.gm_policy import decide_wisdom, next_target_color, score_training, ancestors_action
from scenarios.gm_state import empty_gm_dict, GMRunState
from scenarios import gm_policy


def base_state(**overrides):
  state = {
    "year": "Classic Year Early Oct",
    "turn": 5,
    "energy_level": 80,
    "max_energy": 100,
    "date_event_available": False,
    "criteria": "fans",
    "training_results": {
      "spd": {
        "failure": 0,
        "total_supports": 2,
        "total_hints": 0,
        "friendship_levels": {"gray": 0, "blue": 1, "green": 0, "yellow": 1, "max": 0},
        "total_friendship_levels": {"gray": 0, "blue": 1, "green": 0, "yellow": 1, "max": 0},
        "gm_fragment": {"color": "blue", "type": "spd", "double": False},
        "ancestors": 0,
      }
    },
    "gm": empty_gm_dict(),
  }
  state["gm"]["goddess_levels"] = {"red": 1, "blue": 1, "yellow": 1}
  state["gm"]["table"] = [{"filled": False, "color": None, "type": None} for _ in range(8)]
  for k, v in overrides.items():
    if k == "gm":
      state["gm"].update(v)
    else:
      state[k] = v
  run = GMRunState()
  gm_policy.enrich_gm_for_policy(state, run)
  return state


class TestGmPolicy(unittest.TestCase):
  def test_finale_forces_red_target(self):
    state = base_state(year="Finale Underway")
    self.assertEqual(next_target_color(state), "red")

  def test_late_dec_activates_red(self):
    state = base_state(year="Classic Year Late Dec", gm={"wisdom_pending": "red"})
    decision = decide_wisdom(state)
    self.assertTrue(decision["activate"])
    self.assertIn("late_dec", decision["reason"])

  def test_late_dec_race_day_activates_any_pending(self):
    # Goal race then SWBC/WBC back-to-back — fire burst before racing.
    state = base_state(
      year="Senior Year Late Dec",
      turn="Race Day",
      gm={"wisdom_pending": "red"},
    )
    decision = decide_wisdom(state)
    self.assertTrue(decision["activate"])
    self.assertIn("late_dec_race_day", decision["reason"])

    state_blue = base_state(
      year="Senior Year Late Dec",
      turn="Race Day",
      gm={"wisdom_pending": "blue"},
    )
    decision_blue = decide_wisdom(state_blue)
    self.assertTrue(decision_blue["activate"])
    self.assertIn("late_dec_race_day", decision_blue["reason"])

  def test_hold_red_before_late_dec(self):
    state = base_state(year="Classic Year Early Dec", gm={"wisdom_pending": "red"})
    decision = decide_wisdom(state)
    self.assertFalse(decision["activate"])

  def test_just_acquired_wisdom_activates(self):
    from scenarios.gm_state import gm_run_state
    gm_run_state.just_acquired_wisdom = True
    gm_run_state.wisdom_ready_latched = True
    try:
      state = base_state(gm={"wisdom_pending": "yellow", "wisdom_button_visible": True})
      # Yellow would normally hold for rainbows — still absorb after the popup.
      decision = decide_wisdom(state)
      self.assertTrue(decision["activate"])
      self.assertEqual(decision["reason"], "just_acquired")
    finally:
      gm_run_state.just_acquired_wisdom = False
      gm_run_state.wisdom_ready_latched = False

  def test_red_fires_instead_of_rest_when_energy_low(self):
    from scenarios.gm_policy import should_skip_rest_for_red_wisdom
    state = base_state(
      year="Junior Year Late Oct",
      energy_level=32,
      gm={"wisdom_pending": "red"},
    )
    self.assertTrue(should_skip_rest_for_red_wisdom(state))
    decision = decide_wisdom(state)
    self.assertTrue(decision["activate"])
    self.assertIn("energy", decision["reason"])

  def test_junior_hold_red_still_fires_when_energy_low(self):
    old = gm_policy._cfg
    gm_policy._cfg = lambda name, default=None: (
      "hold_for_late_dec" if name == "GM_JUNIOR_RED_POLICY" else old(name, default)
    )
    try:
      state = base_state(
        year="Junior Year Late Oct",
        energy_level=28,
        gm={"wisdom_pending": "red"},
      )
      decision = decide_wisdom(state)
      self.assertTrue(decision["activate"])
    finally:
      gm_policy._cfg = old

  def test_blue_activates_on_multi_support(self):
    state = base_state(gm={"wisdom_pending": "blue"})
    decision = decide_wisdom(state)
    self.assertTrue(decision["activate"])

  def test_yellow_on_dead_turn(self):
    state = base_state(
      gm={"wisdom_pending": "yellow"},
      training_results={
        "spd": {
          "failure": 0,
          "total_supports": 2,
          "total_hints": 0,
          "friendship_levels": {"gray": 1, "blue": 1, "green": 0, "yellow": 0, "max": 0},
          "total_friendship_levels": {"gray": 1, "blue": 1, "green": 0, "yellow": 0, "max": 0},
          "gm_fragment": {"color": "yellow", "type": "spd", "double": False},
        }
      },
    )
    decision = decide_wisdom(state)
    self.assertTrue(decision["activate"])
    self.assertIn("dead", decision["reason"])

  def test_finale_holds_red_until_race(self):
    state = base_state(year="Finale Underway", turn=3, gm={"wisdom_pending": "red"})
    decision = decide_wisdom(state)
    self.assertFalse(decision["activate"])

  def test_gm_underway_finale_red_on_finals_button(self):
    from scenarios.gm_calendar import normalize_year_label, is_finale
    self.assertEqual(normalize_year_label("GM Underway"), "Finale Underway")
    self.assertTrue(is_finale("GM Underway"))
    state = base_state(
      year="GM Underway",
      turn="Race Day",
      gm={"wisdom_pending": "red"},
    )
    state["gm_finals_race_available"] = True
    decision = decide_wisdom(state)
    self.assertTrue(decision["activate"])
    self.assertIn("finale_red", decision["reason"])

  def test_finale_clears_yellow_to_farm_red(self):
    state = base_state(year="Finale Underway", turn=2, gm={"wisdom_pending": "yellow"})
    decision = decide_wisdom(state)
    self.assertTrue(decision["activate"])
    self.assertIn("clear_non_red", decision["reason"])

  def test_score_training_positive(self):
    state = base_state()
    td = state["training_results"]["spd"]
    score = score_training("spd", td, state)
    self.assertGreater(score, 0)

  def test_prefer_date_over_rest(self):
    state = base_state(energy_level=40, date_event_available=True)
    state["gm"]["ancestors"]["date_available"] = True
    action = ancestors_action(state)
    self.assertEqual(action["action"], "date")


if __name__ == "__main__":
  unittest.main()
