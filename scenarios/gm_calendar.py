"""Calendar helpers for Grand Masters turns."""

from __future__ import annotations

import difflib

import utils.constants as constants

YEAR_INDEX = {"Junior": 0, "Classic": 1, "Senior": 2, "Finale": 3}
TARGET_LEVELS = {"Junior": 1, "Classic": 2, "Senior": 3, "Finale": 3}
SUMMER_MONTHS = ("Early Jul", "Late Jul", "Early Aug", "Late Aug")


def normalize_year_label(year_label):
  """Map OCR / Global EN labels (e.g. 'GM Underway', 'gM Underway') onto TIMELINE."""
  if not year_label:
    return year_label
  text = str(year_label).strip()
  if text in constants.TIMELINE:
    return text
  lowered = text.lower().replace(" ", "")
  # Global EN finale lobby shows "GM Underway." (URA-style configs still use Finale Underway).
  if (
    "underway" in lowered
    or lowered in ("gmunderway", "gmunerway", "finaleunderway", "gmunderway.")
    or lowered.startswith("gmunder")
  ):
    return "Finale Underway"
  # Closest timeline entry by simple containment / ratio.
  for label in constants.TIMELINE:
    compact = label.lower().replace(" ", "")
    if compact in lowered or lowered in compact:
      return label
  # OCR month typos: "Late Ayg" → "Late Aug", "Jui" → "Jul", etc.
  matches = difflib.get_close_matches(text, constants.TIMELINE, n=1, cutoff=0.82)
  if matches:
    return matches[0]
  return text


def year_key(year_label):
  year_label = normalize_year_label(year_label)
  if not year_label:
    return "Junior"
  if "Finale" in year_label:
    return "Finale"
  return year_label.split()[0]


def year_index(year_label):
  return YEAR_INDEX.get(year_key(year_label), 0)


def target_level_for_year(year_label):
  return TARGET_LEVELS.get(year_key(year_label), 1)


def is_summer(year_label):
  year_label = normalize_year_label(year_label)
  if not year_label or "Finale" in year_label:
    return False
  return any(m in year_label for m in SUMMER_MONTHS)


def is_late_dec(year_label):
  return bool(year_label) and "Late Dec" in normalize_year_label(year_label)


def is_finale(year_label):
  if not year_label:
    return False
  raw = str(year_label).lower()
  if "gm" in raw and "underway" in raw:
    return True
  return "Finale" in normalize_year_label(year_label)


def months_label(year_label):
  year_label = normalize_year_label(year_label)
  if not year_label:
    return ""
  if "Finale" in year_label:
    return "Finale"
  parts = year_label.split()
  if len(parts) >= 3:
    return " ".join(parts[2:])
  return year_label


def _late_dec_label_for_year(year_label):
  key = year_key(year_label)
  if key == "Junior":
    return "Junior Year Late Dec"
  if key == "Classic":
    return "Classic Year Late Dec"
  if key == "Senior":
    return "Senior Year Late Dec"
  return None


def turns_to_late_dec(year_label):
  """Half-month slots remaining until this year's Late Dec (0 if already there)."""
  if not year_label or year_label not in constants.TIMELINE:
    return None
  if is_finale(year_label):
    return None
  target = _late_dec_label_for_year(year_label)
  if target is None or target not in constants.TIMELINE:
    return None
  current_idx = constants.TIMELINE.index(year_label)
  target_idx = constants.TIMELINE.index(target)
  return max(0, target_idx - current_idx)


def finale_turn(state_or_run):
  """
  Estimate finale training turn 1..5 or 'final_race'.

  Uses persisted finale_turns_seen when available; falls back to turn OCR
  when state provides it.
  """
  year = ""
  turn = None
  seen = 0
  if isinstance(state_or_run, dict):
    year = state_or_run.get("year", "")
    turn = state_or_run.get("turn")
    gm = state_or_run.get("gm") or {}
    run = gm.get("run") or {}
    seen = run.get("finale_turns_seen", 0)
  else:
    seen = getattr(state_or_run, "finale_turns_seen", 0)

  if not is_finale(year):
    return None
  if turn == "Race Day":
    return "final_race"
  if isinstance(turn, int) and turn == 0:
    return "final_race"
  # Global EN GM Underway calendar digit is turns *remaining* (5 → first training turn).
  if isinstance(turn, int) and 1 <= turn <= 5:
    return min(6 - turn, 5)
  if seen > 0:
    return min(seen, 5)
  return 1


def build_calendar(year_label, turn=None, run_state=None):
  year_label = normalize_year_label(year_label)
  fin = is_finale(year_label)
  finale_info = None
  if fin:
    payload = {"year": year_label, "turn": turn, "gm": {"run": run_state.to_dict() if run_state else {}}}
    finale_info = finale_turn(payload)
  return {
    "turns_to_late_dec": turns_to_late_dec(year_label),
    "year_idx": year_index(year_label),
    "is_summer": is_summer(year_label),
    "is_late_dec": is_late_dec(year_label),
    "is_finale": fin,
    "finale_turn": finale_info,
    "months_label": months_label(year_label),
  }
