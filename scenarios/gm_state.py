"""Persisted Grand Masters run state across turns."""

from __future__ import annotations

from copy import deepcopy


def empty_slot():
  return {"filled": False, "color": None, "type": None}


def empty_table():
  return [empty_slot() for _ in range(8)]


def empty_option_fragment():
  return {"color": None, "type": None, "double": False}


def empty_gm_dict():
  return {
    "table": empty_table(),
    "fragment_count": 0,
    "slot_next": 1,
    "wisdom_pending": None,
    "wisdom_button_visible": False,
    "burst_active": None,
    "goddess_levels": {"red": 0, "blue": 0, "yellow": 0},
    "option_fragments": {
      "spd": empty_option_fragment(),
      "sta": empty_option_fragment(),
      "pwr": empty_option_fragment(),
      "guts": empty_option_fragment(),
      "wit": empty_option_fragment(),
      "rest": empty_option_fragment(),
      "recreation": empty_option_fragment(),
      "race": empty_option_fragment(),
    },
    "projected_color": "unknown",
    "ancestors": {
      "present_on": [],
      "passion": False,
      "passion_turns_left_est": 0,
      "date_available": False,
      "dates_done": 0,
      "bond_level": None,
      "first_clicked": False,
    },
    "calendar": {
      "turns_to_late_dec": None,
      "year_idx": 0,
      "is_summer": False,
      "is_late_dec": False,
      "is_finale": False,
      "finale_turn": None,
      "months_label": "",
    },
    "target_color": "blue",
    "wisdom_hold_turns": 0,
  }


class GMRunState:
  """Mutable counters that survive across turns within one career."""

  def __init__(self):
    self.reset()

  def reset(self):
    self.bursts_by_color = {"red": 0, "blue": 0, "yellow": 0}
    self.bursts_by_year = {"Junior": 0, "Classic": 0, "Senior": 0, "Finale": 0}
    self.yellow_count = 0
    self.dates_done = 0
    self.passion_turns_left = 0
    self.first_ancestors_click = False
    self.wisdom_hold_turns = 0
    self.last_wisdom_pending = None
    self.finale_turns_seen = 0
    # Lobby has no level row — must open Insight Tree once per bot session after relaunch.
    self.levels_synced_from_tree = False
    self.levels_sync_attempts = 0

  def note_wisdom_pending(self, color):
    if color and color == self.last_wisdom_pending:
      self.wisdom_hold_turns += 1
    elif color:
      self.wisdom_hold_turns = 0
      self.last_wisdom_pending = color
    else:
      self.wisdom_hold_turns = 0
      self.last_wisdom_pending = None

  def sync_goddess_levels(self, levels):
    """Overwrite tracked levels from an Insight Tree screen read."""
    if not levels:
      return
    for color in ("red", "blue", "yellow"):
      if color in levels and levels[color] is not None:
        self.bursts_by_color[color] = int(levels[color])
    self.yellow_count = int(self.bursts_by_color.get("yellow", 0) or 0)

  def goddess_levels(self):
    return {
      "red": int(self.bursts_by_color.get("red", 0) or 0),
      "blue": int(self.bursts_by_color.get("blue", 0) or 0),
      "yellow": int(self.bursts_by_color.get("yellow", 0) or 0),
    }

  def record_activation(self, color, year_label, screen_levels=None):
    if screen_levels:
      self.sync_goddess_levels(screen_levels)
    elif color:
      self.bursts_by_color[color] = self.bursts_by_color.get(color, 0) + 1
      if color == "yellow":
        self.yellow_count += 1
    if not color and not screen_levels:
      return
    year_key = year_label.split()[0] if year_label else "Junior"
    if year_key not in self.bursts_by_year:
      year_key = "Finale" if "Finale" in (year_label or "") else year_key
    self.bursts_by_year[year_key] = self.bursts_by_year.get(year_key, 0) + 1
    self.wisdom_hold_turns = 0
    self.last_wisdom_pending = None

  def tick_passion(self):
    if self.passion_turns_left > 0:
      self.passion_turns_left -= 1

  def start_passion(self, turns=3):
    self.passion_turns_left = turns

  def to_dict(self):
    return {
      "bursts_by_color": deepcopy(self.bursts_by_color),
      "bursts_by_year": deepcopy(self.bursts_by_year),
      "yellow_count": self.yellow_count,
      "dates_done": self.dates_done,
      "passion_turns_left": self.passion_turns_left,
      "first_ancestors_click": self.first_ancestors_click,
      "wisdom_hold_turns": self.wisdom_hold_turns,
      "finale_turns_seen": self.finale_turns_seen,
    }


# Module-level singleton reset at career start.
gm_run_state = GMRunState()
