"""Guide-faithful Grand Masters decision policy (pure functions)."""

from __future__ import annotations

from scenarios import gm_calendar, gm_tree
from scenarios.gm_state import GMRunState

try:
  import core.config as config
except Exception:  # pragma: no cover - offline unit tests
  config = None


COLORS = ("red", "blue", "yellow")
DEFAULT_ANCESTORS_POINTS = {
  "first_click": 3.5,
  "pre_date": 3.0,
  "pre_outing_green": 1.0,
  "post_date": 2.5,
  "passion_bonus": 1.0,
}


def _cfg(name, default):
  if config is None:
    return default
  return getattr(config, name, default)


def _gm(state):
  return state.get("gm") or {}


def _run(state) -> dict:
  gm = _gm(state)
  return gm.get("run") or {}


def _year_key(state):
  return gm_calendar.year_key(state.get("year", ""))


def _rainbow_count(training_data):
  levels = training_data.get("friendship_levels") or training_data.get("total_friendship_levels") or {}
  return int(levels.get("yellow", 0) or 0) + int(levels.get("max", 0) or 0)


def _support_count(training_data):
  return int(training_data.get("total_supports", 0) or 0)


def _best_training(state):
  results = state.get("training_results") or {}
  best_name = None
  best_key = (-1, -1)
  for name, td in results.items():
    key = (_support_count(td), _rainbow_count(td))
    if key > best_key:
      best_key = key
      best_name = name
  return best_name, results.get(best_name) if best_name else None


def _training_has_ancestors(td, gm):
  if not td:
    return False
  if td.get("ancestors"):
    return True
  present = (gm.get("ancestors") or {}).get("present_on") or []
  return False  # present_on is filled per-training name by caller


def next_target_color(state):
  gm = _gm(state)
  cal = gm.get("calendar") or {}
  levels = gm.get("goddess_levels") or {"red": 0, "blue": 0, "yellow": 0}
  year = state.get("year", "")
  year_k = _year_key(state)

  if cal.get("is_finale") or year_k == "Finale":
    return "red"

  turns_to_dec = cal.get("turns_to_late_dec")
  turns_per = _cfg("GM_TURNS_PER_WISDOM", 6)
  if year_k in ("Classic", "Senior") and turns_to_dec is not None and turns_to_dec <= turns_per:
    return "red"

  junior_red = _cfg("GM_JUNIOR_RED_POLICY", "late_dec_if_race_else_use")
  if year_k == "Junior" and turns_to_dec is not None and turns_to_dec <= turns_per:
    if junior_red == "hold_for_late_dec":
      return "red"
    if junior_red == "late_dec_if_race_else_use" and (
      state.get("turn") == "Race Day" or "Late Dec" in year
    ):
      return "red"

  target_lv = gm_calendar.target_level_for_year(year)
  deficits = {c: max(0, target_lv - int(levels.get(c, 0) or 0)) for c in COLORS}
  # Largest deficit wins; tie-break blue > yellow > red (red reserved for year end).
  order = ("blue", "yellow", "red")
  max_def = max(deficits.values())
  if max_def <= 0:
    return "blue"
  for c in order:
    if deficits[c] == max_def:
      return c
  return "blue"


def _leeway_forces_activate(state, gm):
  cal = gm.get("calendar") or {}
  turns_to = cal.get("turns_to_late_dec")
  if turns_to is None:
    return False
  turns_per = _cfg("GM_TURNS_PER_WISDOM", 6)
  run = _run(state)
  year_k = _year_key(state)
  year_bursts = (run.get("bursts_by_year") or {}).get(year_k, 0)
  planned = 4 if year_k in ("Classic", "Senior") else 3
  remaining = max(0, planned - year_bursts)
  if remaining <= 0:
    return False
  leeway = turns_to - (remaining * turns_per)
  return leeway <= 0


def _pending_color(state):
  gm = _gm(state)
  pending = gm.get("wisdom_pending")
  if pending in COLORS:
    return pending
  if pending == "unknown" or gm.get("wisdom_button_visible"):
    projected = gm.get("projected_color")
    if projected in COLORS:
      return projected
  return pending if pending in COLORS else None


def should_skip_rest_for_red_wisdom(state):
  """Darley (red) restores energy — never rest while that burst is ready or active."""
  gm = _gm(state)
  if gm.get("burst_active") == "red":
    return True
  if _pending_color(state) != "red":
    return False
  year_k = _year_key(state)
  if year_k == "Finale" or (gm.get("calendar") or {}).get("is_finale"):
    return False
  return True


def decide_wisdom(state):
  from scenarios.gm_state import gm_run_state as _run_state

  gm = _gm(state)
  pending = _pending_color(state)
  ready_latched = bool(gm.get("wisdom_button_visible") or getattr(_run_state, "wisdom_ready_latched", False))
  if not pending:
    if gm.get("wisdom_pending") == "unknown" or ready_latched:
      pending = gm.get("projected_color") if gm.get("projected_color") in COLORS else None
      if pending not in COLORS:
        pending = _run_state.last_wisdom_pending if _run_state.last_wisdom_pending in COLORS else None
    if not pending and ready_latched:
      pending = "unknown"
    if not pending:
      return {"activate": False, "reason": "no_pending"}

  cal = gm.get("calendar") or {}
  energy = state.get("energy_level", 100)
  hold_turns = gm.get("wisdom_hold_turns", _run(state).get("wisdom_hold_turns", 0))
  max_hold = _cfg("GM_MAX_HOLD_TURNS", 2)
  year_k = _year_key(state)
  best_name, best_td = _best_training(state)
  rainbows = _rainbow_count(best_td) if best_td else 0
  supports = _support_count(best_td) if best_td else 0
  ancestors_on_best = False
  if best_name and best_td:
    ancestors_on_best = bool(best_td.get("ancestors")) or best_name in ((gm.get("ancestors") or {}).get("present_on") or [])

  # Finale / GM Underway (last ~5 turns + Grand Masters Race):
  # Always aim for a red burst and fire it on the final race screen.
  if cal.get("is_finale") or year_k == "Finale":
    finale_t = cal.get("finale_turn")
    on_final_race = (
      finale_t == "final_race"
      or state.get("turn") == "Race Day"
      or bool(state.get("gm_finals_race_available"))
    )
    if pending == "red":
      if on_final_race:
        return {"activate": True, "reason": "finale_red_race"}
      # Hold red through training turns 1–5 for the Grand Masters Race.
      return {"activate": False, "reason": "finale_hold_red"}
    # Non-red blocks farming the red tree — clear immediately on training turns.
    # On the final race itself, still fire whatever is ready (better than nothing).
    return {"activate": True, "reason": "finale_clear_non_red"}

  # Late Dec Race Day: goal race then year-end GM race (Grow-up/WBC/SWBC) with no
  # training turn between — fire any pending wisdom so both races get the burst.
  if cal.get("is_late_dec") and state.get("turn") == "Race Day":
    return {"activate": True, "reason": f"late_dec_race_day_{pending}"}

  # Just closed Wisdom Acquired: absorb this turn so the lobby is not left on Wisdom Ready.
  if getattr(_run_state, "just_acquired_wisdom", False):
    if pending == "red" and (cal.get("is_finale") or year_k == "Finale"):
      pass
    else:
      return {"activate": True, "reason": "just_acquired"}

  # Red (Darley) restores energy. If this turn would otherwise rest, fire it
  # instead — including Junior hold-for-Late-Dec. Finale still holds for the race.
  if pending == "red" and energy <= 50 and year_k != "Finale" and not cal.get("is_finale"):
    return {"activate": True, "reason": "red_energy_instead_of_rest"}

  if pending == "red":
    if year_k in ("Classic", "Senior"):
      if cal.get("is_late_dec"):
        return {"activate": True, "reason": "late_dec_red"}
      turns_to = cal.get("turns_to_late_dec")
      if turns_to is not None and turns_to <= 6:
        # Hold for Late Dec unless energy emergency.
        if energy <= _cfg("SKIP_TRAINING_ENERGY", 40):
          return {"activate": True, "reason": "red_energy_emergency"}
        return {"activate": False, "reason": "hold_red_for_late_dec"}
      if energy <= 50:
        return {"activate": True, "reason": "red_energy_under_50"}
      if hold_turns >= max_hold and not (turns_to is not None and turns_to <= 6):
        return {"activate": True, "reason": "red_hold_cap"}
      return {"activate": False, "reason": "hold_red_midyear"} if turns_to is not None and turns_to <= 8 else {"activate": True, "reason": "red_use_now"}

    # Junior
    junior_red = _cfg("GM_JUNIOR_RED_POLICY", "late_dec_if_race_else_use")
    if junior_red == "always_use_now":
      return {"activate": True, "reason": "junior_red_always"}
    if junior_red == "hold_for_late_dec":
      if cal.get("is_late_dec"):
        return {"activate": True, "reason": "junior_late_dec_red"}
      if energy <= 50:
        return {"activate": True, "reason": "junior_red_energy"}
      return {"activate": False, "reason": "junior_hold_red"}
    # late_dec_if_race_else_use
    if cal.get("is_late_dec") and (state.get("turn") == "Race Day" or state.get("criteria")):
      return {"activate": True, "reason": "junior_late_dec_if_race"}
    if energy <= 50:
      return {"activate": True, "reason": "junior_red_energy"}
    return {"activate": True, "reason": "junior_red_use"}

  if pending == "blue":
    if supports >= 2 or (supports >= 1 and ancestors_on_best):
      return {"activate": True, "reason": "blue_multi_support"}
    if hold_turns >= max_hold:
      return {"activate": True, "reason": "blue_hold_cap"}
    if _leeway_forces_activate(state, gm):
      return {"activate": True, "reason": "leeway_exhausted"}
    if rainbows >= 1 and hold_turns < max_hold:
      return {"activate": False, "reason": "blue_hold_for_better"}
    if supports >= 1:
      return {"activate": True, "reason": "blue_single_ok"}
    return {"activate": False, "reason": "blue_wait"} if hold_turns < max_hold else {"activate": True, "reason": "blue_hold_cap"}

  if pending == "yellow":
    yellow_cap = _cfg("GM_YELLOW_CAP", 4)
    if _run(state).get("yellow_count", 0) >= yellow_cap and rainbows > 0:
      return {"activate": True, "reason": "yellow_cap_dump"}
    if rainbows == 0 and supports >= 2:
      return {"activate": True, "reason": "yellow_dead_turn"}
    if rainbows == 0 and supports >= 1 and hold_turns >= 1:
      return {"activate": True, "reason": "yellow_near_dead"}
    if hold_turns >= max_hold:
      return {"activate": True, "reason": "yellow_hold_cap"}
    if cal.get("is_summer"):
      return {"activate": True, "reason": "yellow_summer_use"}
    if _leeway_forces_activate(state, gm):
      return {"activate": True, "reason": "leeway_exhausted"}
    return {"activate": False, "reason": "yellow_hold"}

  if _leeway_forces_activate(state, gm):
    return {"activate": True, "reason": "leeway_exhausted"}

  return {"activate": True, "reason": "unknown_pending_use"}


def ancestors_action(state):
  """Return preferred energy action: 'date' | 'rest' | 'none'."""
  gm = _gm(state)
  ancestors = gm.get("ancestors") or {}
  cal = gm.get("calendar") or {}
  energy = state.get("energy_level", 100)
  skip_energy = _cfg("SKIP_TRAINING_ENERGY", 40)

  if energy >= 50:
    return {"action": "none", "reason": "energy_ok"}

  if should_skip_rest_for_red_wisdom(state):
    return {"action": "none", "reason": "red_wisdom_covers_energy"}

  if cal.get("is_summer"):
    if state.get("date_event_available") and ancestors.get("date_available"):
      # Dates unavailable in summer per guides — rest.
      return {"action": "rest", "reason": "summer_no_date"}
    return {"action": "rest", "reason": "summer_rest"}

  if ancestors.get("date_available") or state.get("date_event_available"):
    return {"action": "date", "reason": "prefer_ancestors_date"}

  if energy < skip_energy or energy < 45:
    return {"action": "rest", "reason": "pre_date_rest"}
  return {"action": "none", "reason": "wait"}


def ancestors_points(training_data, gm, training_name=None):
  ancestors = gm.get("ancestors") or {}
  present = training_name in (ancestors.get("present_on") or []) if training_name else False
  if not present and not training_data.get("ancestors"):
    return 0.0
  pts = DEFAULT_ANCESTORS_POINTS
  if not ancestors.get("first_clicked"):
    return pts["first_click"]
  if not ancestors.get("date_available") and ancestors.get("dates_done", 0) == 0:
    bond = ancestors.get("bond_level")
    if bond in ("green", "yellow", "max"):
      return pts["pre_outing_green"]
    return pts["pre_date"]
  score = pts["post_date"]
  if ancestors.get("passion") or ancestors.get("passion_turns_left_est", 0) > 0:
    score += pts["passion_bonus"]
  return score


def fragment_points(frag, gm, target_color):
  if not frag or not frag.get("color"):
    return 0.0
  n = 2 if frag.get("double") else 1
  pts = float(n)
  table = gm.get("table") or []
  color = frag.get("color")
  dP = gm_tree.probability_delta_for_fragment(table, color, target_color)
  slot = gm_tree.critical_slot_index(table)
  critical = slot in (1, 5)
  weight = _cfg("GM_CRITICAL_COLOR_WEIGHT", 6.0) if critical else _cfg("GM_COLOR_WEIGHT", 3.0)
  # Finale: heavily prefer red jewels so the Grand Masters Race burst is red.
  cal = gm.get("calendar") or {}
  if (cal.get("is_finale") or target_color == "red") and color == "red":
    weight *= 1.75
    pts += 1.5 * n
  elif cal.get("is_finale") and color != "red":
    pts -= 0.75 * n
  pts += weight * dP
  return pts


def score_training(name, training_data, state):
  gm = _gm(state)
  target = gm.get("target_color") or next_target_color(state)
  pts = 0.0

  levels = training_data.get("friendship_levels") or training_data.get("total_friendship_levels") or {}
  for level, count in levels.items():
    count = int(count or 0)
    if level in ("gray", "blue", "green", "yellow"):
      pts += 1.0 * count  # bond layer
    if level in ("yellow", "max"):
      pts += 1.0 * count  # rainbow

  pts += 1.0 * int(training_data.get("total_hints", 0) or 0)
  if name == "wit":
    pts += 1.5

  pts += ancestors_points(training_data, gm, training_name=name)

  failure = float(training_data.get("failure", 0) or 0)
  pts *= max(0.0, 1.0 - failure / 100.0)

  frag = training_data.get("gm_fragment") or (gm.get("option_fragments") or {}).get(name)
  pts += fragment_points(frag, gm, target)

  # Slot-1 golden rule: prefer staying above 50 energy when locking color.
  slot = gm_tree.critical_slot_index(gm.get("table") or [])
  energy = state.get("energy_level", 100)
  if slot == 1 and energy < 50 and name != "wit":
    pts -= 1.5

  return pts


def score_rest_or_date(state):
  year_idx = gm_calendar.year_index(state.get("year", ""))
  rest = 3.5 if year_idx == 0 else 4.0
  gm = _gm(state)
  target = gm.get("target_color") or next_target_color(state)
  rest_frag = (gm.get("option_fragments") or {}).get("rest")
  rest += fragment_points(rest_frag, gm, target)

  date = rest
  ancestors = gm.get("ancestors") or {}
  if ancestors.get("date_available") or state.get("date_event_available"):
    date += 1.0
    rec_frag = (gm.get("option_fragments") or {}).get("recreation")
    date += fragment_points(rec_frag, gm, target) * 0.25
  return {"rest": rest, "date": date}


def enrich_gm_for_policy(state, run_state: GMRunState | None = None):
  """Fill derived fields used by decide/score (mutates state['gm'])."""
  gm = state.setdefault("gm", {})
  if run_state is not None:
    gm["run"] = run_state.to_dict()
    gm["wisdom_hold_turns"] = run_state.wisdom_hold_turns
    ancestors = gm.setdefault("ancestors", {})
    ancestors["dates_done"] = run_state.dates_done
    ancestors["first_clicked"] = run_state.first_ancestors_click
    ancestors["passion_turns_left_est"] = run_state.passion_turns_left
    if run_state.passion_turns_left > 0:
      ancestors["passion"] = True
  gm["calendar"] = gm_calendar.build_calendar(state.get("year", ""), state.get("turn"), run_state)
  gm["projected_color"] = gm_tree.projected_burst_color(gm.get("table") or [])
  gm["target_color"] = next_target_color(state)
  gm["fragment_count"] = gm_tree.fragment_count(gm.get("table") or [])
  next_slot = gm_tree.critical_slot_index(gm.get("table") or [])
  gm["slot_next"] = next_slot if next_slot else 9
  return state
