"""Persisted Grand Masters run state across turns."""

from __future__ import annotations

import json
import os
from copy import deepcopy

GM_RUN_STATE_PATH = os.path.join("logs", "gm_run_state.json")

# End-run event "Those Who Ran Before": Darley (red), Byerley (yellow), Godolphin (blue).
GODDESS_SKILL_CHOICE_ORDER = ("red", "yellow", "blue")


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
    self.saved_year = ""
    self.burst_active = None
    self.loaded_from_disk = False
    self.wisdom_ready_latched = False
    self.just_acquired_wisdom = False

  def mark_wisdom_acquired(self):
    """Lobby popup was closed; Tree should now show Wisdom Ready until we absorb."""
    self.wisdom_ready_latched = True
    self.just_acquired_wisdom = True

  def note_wisdom_pending(self, color):
    if color and color == self.last_wisdom_pending:
      self.wisdom_hold_turns += 1
    elif color:
      self.wisdom_hold_turns = 0
      self.last_wisdom_pending = color
    elif self.wisdom_ready_latched:
      # Don't forget a ready burst because one lobby screenshot missed the banner.
      return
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
      self.wisdom_ready_latched = False
      self.just_acquired_wisdom = False
      return
    year_key = year_label.split()[0] if year_label else "Junior"
    if "Finale" in (year_label or "") or "Underway" in (year_label or ""):
      year_key = "Finale"
    if year_key not in self.bursts_by_year:
      year_key = "Finale"
    self.bursts_by_year[year_key] = self.bursts_by_year.get(year_key, 0) + 1
    self.wisdom_hold_turns = 0
    self.last_wisdom_pending = None
    self.wisdom_ready_latched = False
    self.just_acquired_wisdom = False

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
      "saved_year": self.saved_year,
      "burst_active": self.burst_active,
      "levels_synced_from_tree": self.levels_synced_from_tree,
      "wisdom_ready_latched": self.wisdom_ready_latched,
    }

  def from_dict(self, data):
    if not data:
      return
    self.bursts_by_color.update(data.get("bursts_by_color") or {})
    self.bursts_by_year.update(data.get("bursts_by_year") or {})
    self.yellow_count = int(data.get("yellow_count", self.yellow_count) or 0)
    self.dates_done = int(data.get("dates_done", self.dates_done) or 0)
    self.passion_turns_left = int(data.get("passion_turns_left", self.passion_turns_left) or 0)
    self.first_ancestors_click = bool(data.get("first_ancestors_click", self.first_ancestors_click))
    self.wisdom_hold_turns = int(data.get("wisdom_hold_turns", self.wisdom_hold_turns) or 0)
    self.finale_turns_seen = int(data.get("finale_turns_seen", self.finale_turns_seen) or 0)
    self.saved_year = data.get("saved_year") or self.saved_year
    self.burst_active = data.get("burst_active")
    if data.get("levels_synced_from_tree"):
      self.levels_synced_from_tree = True
    self.wisdom_ready_latched = bool(data.get("wisdom_ready_latched", False))

  def save(self, year_label=""):
    if year_label:
      self.saved_year = year_label
    try:
      os.makedirs(os.path.dirname(GM_RUN_STATE_PATH) or ".", exist_ok=True)
      with open(GM_RUN_STATE_PATH, "w", encoding="utf-8") as fh:
        json.dump(self.to_dict(), fh, indent=2)
    except Exception:
      pass

  def load_if_compatible(self, current_year=""):
    """Restore mid-career relaunch state when the save is from this career (not a later one)."""
    if not os.path.isfile(GM_RUN_STATE_PATH):
      return False
    try:
      with open(GM_RUN_STATE_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    except Exception:
      return False
    saved_year = data.get("saved_year") or ""
    if not _same_career(saved_year, current_year):
      return False
    self.from_dict(data)
    self.loaded_from_disk = True
    return True


def _same_career(saved_year, current_year):
  """False when the save looks like a *later* career than the live lobby (new run)."""
  try:
    from scenarios.gm_calendar import normalize_year_label
    import utils.constants as constants
    saved = normalize_year_label(saved_year) if saved_year else ""
    current = normalize_year_label(current_year) if current_year else ""
  except Exception:
    saved, current = saved_year or "", current_year or ""
  if not saved:
    return True
  if not current:
    return True
  try:
    import utils.constants as constants
    timeline = constants.TIMELINE
    if saved in timeline and current in timeline:
      # New career starts earlier than a leftover Finale/Senior save.
      return timeline.index(current) >= timeline.index(saved) - 1
  except Exception:
    pass
  return True


def pick_goddess_skill_color(levels):
  """Highest Lv4+ goddess, else highest overall. Choice order: red, yellow, blue."""
  levels = levels or {}
  preferred = [c for c in GODDESS_SKILL_CHOICE_ORDER if int(levels.get(c, 0) or 0) >= 4]
  pool = preferred or list(GODDESS_SKILL_CHOICE_ORDER)
  return max(pool, key=lambda c: int(levels.get(c, 0) or 0))


def goddess_skill_choice_index(levels):
  """1-based event choice index for Those Who Ran Before."""
  color = pick_goddess_skill_color(levels)
  return GODDESS_SKILL_CHOICE_ORDER.index(color) + 1


# Module-level singleton reset at career start.
gm_run_state = GMRunState()
