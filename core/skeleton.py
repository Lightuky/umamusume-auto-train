import pyautogui
import os
import cv2
import sys

from utils.tools import sleep, get_secs, click
from core.state import collect_main_state, collect_training_state, clear_aptitudes_cache
from utils.shared import CleanDefaultDict
import core.config as config
from PIL import ImageGrab
from core.actions import Action
import utils.constants as constants
from scenarios.unity import unity_cup_function
from scenarios.grandmasters import handle_gm_lobby_popups, activate_wisdom
from scenarios.gm_state import gm_run_state
from scenarios import gm_policy
from core.events import select_event
from core.claw_machine import play_claw_machine
from core.skill import buy_skill, init_skill_py

pyautogui.useImageNotFoundException(False)

import core.bot as bot
from utils.log import info, warning, error, debug, log_encoded, args, record_turn, user_info_block, VERSION
from utils.device_action_wrapper import BotStopException
import utils.device_action_wrapper as device_action
from utils.notifications import on_progress, reset_progress_tracking, StopReason

from core.strategies import Strategy
from utils.adb_actions import init_adb

templates = {
  "next": "assets/buttons/next_btn.png",
  "next2": "assets/buttons/next2_btn.png",
  "event": "assets/icons/event_choice_1.png",
  "inspiration": "assets/buttons/inspiration_btn.png",
  "cancel": "assets/buttons/cancel_btn.png",
  "retry": "assets/buttons/retry_btn.png",
  "tazuna": "assets/ui/tazuna_hint.png",
  "infirmary": "assets/buttons/infirmary_btn.png",
  "claw_btn": "assets/buttons/claw_btn.png",
  "claw_btn_2": "assets/buttons/claw_btn_2.png",
  "ok_2_btn": "assets/buttons/ok_2_btn.png"
}

cached_templates = device_action.cache_templates(templates)

unity_templates = {
  "close_btn": "assets/buttons/close_btn.png",
  "unity_cup_btn": "assets/unity/unity_cup_btn.png",
  "unity_banner_mid_screen": "assets/unity/unity_banner_mid_screen.png"
}

gm_templates = {
  "close_btn": "assets/buttons/close_btn.png",
  # Year-end / finals only — generic Race Day matches normal career goal races.
  "gm_finals_race_btn": "assets/grandmasters/gm_finals_race_btn.png",
  "gm_race_grow_up": "assets/grandmasters/gm_race_grow_up.png",
  "gm_race_wbc": "assets/grandmasters/gm_race_wbc.png",
  "gm_race_swbc": "assets/grandmasters/gm_race_swbc.png",
  "wisdom_acquired_popup_name": "assets/grandmasters/whisdom_acquired_popup_name.png",
  "insight_tree_wisdom_ready_btn": "assets/grandmasters/insight_tree_whisdom_ready_btn.png",
}

cached_unity_templates = device_action.cache_templates(unity_templates)
cached_gm_templates = device_action.cache_templates({
  k: v for k, v in gm_templates.items() if os.path.isfile(v)
}) if any(os.path.isfile(v) for v in gm_templates.values()) else {}

def _try_activate_gm_wisdom(state_obj, context="turn", force=False):
  """
  Activate Divine Wisdom when policy says so.
  Race Day never reaches strategy.decide, so callers must invoke this explicitly.
  Returns True if absorb succeeded.
  """
  if constants.SCENARIO_NAME != "grandmasters":
    return False
  gm = state_obj.get("gm") or {}
  pending = gm.get("wisdom_pending")
  visible = bool(gm.get("wisdom_button_visible") or gm_run_state.wisdom_ready_latched)
  if pending == "unknown":
    projected = gm.get("projected_color")
    pending = projected if projected in ("red", "blue", "yellow") else None
  if pending not in ("red", "blue", "yellow"):
    pending = gm_run_state.last_wisdom_pending if gm_run_state.last_wisdom_pending in ("red", "blue", "yellow") else pending
  if not pending and not visible and not force:
    return False

  from scenarios.gm_policy import decide_wisdom, enrich_gm_for_policy
  enrich_gm_for_policy(state_obj, gm_run_state)
  if force:
    should = bool(pending) or visible
    reason = "strategy_requested"
  else:
    wisdom = decide_wisdom(state_obj)
    should = bool(wisdom.get("activate"))
    reason = wisdom.get("reason")
  if not should:
    return False

  pending = pending or (state_obj.get("gm") or {}).get("wisdom_pending")
  info(f"GM wisdom activate before {context} ({pending}, {reason}).")
  absorb_opts = {"gm_pending_color": pending}
  absorb_result = activate_wisdom(absorb_opts)
  if not absorb_result:
    warning("GM wisdom activation failed; continuing without burst.")
    return False

  screen_levels = absorb_result if isinstance(absorb_result, dict) else None
  if pending or screen_levels:
    gm_run_state.record_activation(pending, state_obj.get("year", ""), screen_levels=screen_levels)
  if pending == "blue":
    gm_run_state.start_passion()
  if state_obj.get("gm") is None:
    state_obj["gm"] = {}
  state_obj["gm"]["burst_active"] = pending
  gm_run_state.burst_active = pending
  state_obj["gm"]["wisdom_pending"] = None
  state_obj["gm"]["wisdom_button_visible"] = False
  state_obj["gm"]["goddess_levels"] = gm_run_state.goddess_levels()
  gm_run_state.save(state_obj.get("year", ""))
  return True


def detect_scenario():
  screenshot = device_action.screenshot()
  if not device_action.locate_and_click("assets/buttons/details_btn.png", confidence=0.75, min_search_time=get_secs(2), region_ltrb=constants.SCREEN_TOP_BBOX):
    error("Details button not found.")
    raise ValueError("Details button not found.")
  sleep(0.5)
  screenshot = device_action.screenshot()
  # find files in assets/scenario_banner make them the same as templates
  scenario_banners = {f.split(".")[0]: f"assets/scenario_banner/{f}" for f in os.listdir("assets/scenario_banner") if f.endswith(".png")}
  matches = device_action.multi_match_templates(scenario_banners, screenshot=screenshot, stop_after_first_match=True)
  device_action.locate_and_click("assets/buttons/close_btn.png", min_search_time=get_secs(1))
  sleep(0.5)
  for name, match in matches.items():
    if match:
      return name
  raise ValueError("No scenario banner matched.")

LIMIT_TURNS = args.limit_turns
if LIMIT_TURNS is None:
  LIMIT_TURNS = 0

non_match_count = 0
action_count=0
last_state = CleanDefaultDict()

def career_lobby(dry_run_turn=False):
  global last_state, action_count, non_match_count
  non_match_count = 0
  action_count=0
  sleep(1)
  bot.PREFERRED_POSITION_SET = False
  constants.SCENARIO_NAME = ""
  gm_run_state.reset()
  clear_aptitudes_cache()
  strategy = Strategy()
  init_adb()
  init_skill_py()
  reset_progress_tracking()
  last_state = CleanDefaultDict()
  try:
    while bot.is_bot_running:
      sleep(1)
      device_action.flush_screenshot_cache()
      screenshot = device_action.screenshot()

      if non_match_count > 20:
        info("Career lobby stuck, quitting.")
        complete_career_btn = device_action.locate("assets/buttons/complete_career_btn.png", min_search_time=get_secs(2))
        if complete_career_btn is not None:
          device_action.stop_bot(StopReason.FINISHED, f"assets/notifications/{config.SUCCESS_NOTIFICATION}", volume = config.NOTIFICATION_VOLUME)
        else:
          device_action.stop_bot(StopReason.STUCK, f"assets/notifications/{config.ERROR_NOTIFICATION}", volume = config.NOTIFICATION_VOLUME)
      if constants.SCENARIO_NAME == "":
        info("Trying to find what scenario we're on.")
        if device_action.locate_and_click("assets/unity/unity_cup_btn.png", min_search_time=get_secs(1)):
          constants.SCENARIO_NAME = "unity"
          info("Unity race detected, calling unity cup function. If this is not correct, please report this.")
          unity_cup_function()
          continue

      matches = device_action.match_cached_templates(cached_templates, region_ltrb=constants.GAME_WINDOW_BBOX, threshold=0.9, stop_after_first_match=True)
      def click_match(matches):
        if matches and len(matches) > 0:
          x, y, w, h = matches[0]
          cx = x + w // 2
          cy = y + h // 2
          return device_action.click(target=(cx, cy), text=f"Clicked match: {matches[0]}")
        return False

      # modify this portion to get event data out instead. Maybe call collect state or a partial version of it.
      if len(matches.get("event", [])) > 0:
        select_event()
        continue
      if click_match(matches.get("inspiration")):
        debug("Pressed inspiration.")
        non_match_count = 0
        continue
      if click_match(matches.get("next")):
        debug("Pressed next.")
        non_match_count = 0
        continue
      if click_match(matches.get("next2")):
        debug("Pressed next2.")
        non_match_count = 0
        continue
      if matches.get("cancel", False):
        clock_icon = device_action.match_template("assets/icons/clock_icon.png", screenshot=screenshot, threshold=0.9)
        if clock_icon:
          debug("Lost race, wait for input.")
          non_match_count += 1
        elif click_match(matches.get("cancel")):
          debug("Pressed cancel.")
          non_match_count = 0
        continue
      if click_match(matches.get("retry")):
        debug("Pressed retry.")
        non_match_count = 0
        continue

      # adding skip function for claw machine
      if matches.get("claw_btn", False) or matches.get("claw_btn_2", False):
        if not config.USE_SKIP_CLAW_MACHINE:
          info("Claw machine detected, but skip is disabled. Stopping the bot for manual play.")
          device_action.stop_bot(StopReason.CLAW_MACHINE, f"assets/notifications/{config.INFO_NOTIFICATION}", volume=config.NOTIFICATION_VOLUME)
          continue

        claw_match = ""
        if matches.get("claw_btn", False):
          claw_match = matches["claw_btn"][0]
        elif matches.get("claw_btn_2", False):
          claw_match = matches["claw_btn_2"][0]
        else:
          warning("Got into claw machine match but there's no match in both versions, this should never happen.")
          continue

        sleep(0.5)
        play_claw_machine(claw_match)
        debug("Played claw machine.")
        non_match_count = 0
        continue

      if click_match(matches.get("ok_2_btn")):
        debug("Pressed Okay button.")
        non_match_count = 0
        continue

      if constants.SCENARIO_NAME == "unity":
        unity_matches = device_action.match_cached_templates(cached_unity_templates, region_ltrb=constants.GAME_WINDOW_BBOX)
        if click_match(unity_matches.get("unity_cup_btn")):
          debug("Pressed unity cup.")
          unity_cup_function()
          non_match_count = 0
          continue
        if click_match(unity_matches.get("close_btn")):
          debug("Pressed close.")
          non_match_count = 0
          continue
        if click_match(unity_matches.get("unity_banner_mid_screen")):
          debug("Unity banner mid screen found. Starting over.")
          non_match_count = 0
          continue

      if constants.SCENARIO_NAME == "grandmasters":
        if handle_gm_lobby_popups():
          non_match_count = 0
          continue
        # Recover if a prior GM race click-through stalled on the paddock screen.
        if device_action.locate(
          "assets/buttons/view_results.png",
          min_search_time=get_secs(0.3),
          region_ltrb=constants.SCREEN_BOTTOM_BBOX,
        ):
          from core.actions import start_race
          info("GM paddock (View Results) detected — resuming normal race pipeline.")
          start_race()
          non_match_count = 0
          continue
        if cached_gm_templates:
          gm_matches = device_action.match_cached_templates(cached_gm_templates, region_ltrb=constants.GAME_WINDOW_BBOX)
          # Detect year-end / finals race banners BEFORE clicking — activate wisdom first
          # (finale red burst must land before Grand Masters Race).
          gm_race_key = None
          for key in ("gm_finals_race_btn", "gm_race_grow_up", "gm_race_wbc", "gm_race_swbc"):
            if gm_matches.get(key) and len(gm_matches.get(key)) > 0:
              gm_race_key = key
              break
          if gm_race_key:
            info(f"GM race banner detected ({gm_race_key}) — checking wisdom before entering.")
            # Minimal state so finale policy can decide (red hold vs fire on finals).
            pre = {
              "year": "Finale Underway" if gm_race_key == "gm_finals_race_btn" else constants.SCENARIO_NAME,
              "turn": "Race Day",
              "gm_finals_race_available": gm_race_key == "gm_finals_race_btn",
              "gm": {},
            }
            try:
              from scenarios.grandmasters import collect_gm_state
              # Prefer real year from last_state when available.
              if last_state and last_state.get("year"):
                pre["year"] = last_state["year"]
              collect_gm_state(pre)
              if gm_race_key == "gm_finals_race_btn":
                pre["gm_finals_race_available"] = True
                if pre.get("gm") is not None:
                  pre["gm"]["calendar"] = pre.get("gm", {}).get("calendar") or {}
              _try_activate_gm_wisdom(pre, context=f"before_{gm_race_key}")
            except Exception as e:
              warning(f"GM pre-race wisdom check failed: {e}")
            click_match(gm_matches.get(gm_race_key))
            from scenarios.grandmasters import grandmasters_race_function
            grandmasters_race_function()
            non_match_count = 0
            continue
          if click_match(gm_matches.get("close_btn")):
            non_match_count = 0
            continue

      if not matches.get("tazuna"):
        print(".", end="")
        non_match_count += 1
        continue
      else:
        sys.stdout.write('\r\x1b[2K'); sys.stdout.flush()
        debug("Tazuna matched, moving to state collection.")
        if constants.SCENARIO_NAME == "":
          scenario_name = detect_scenario()
          info(f"Scenario detected: {scenario_name}, if this is not correct, please report this.")
          constants.SCENARIO_NAME = scenario_name
        if (
          constants.SCENARIO_NAME == "grandmasters"
          and not gm_run_state.levels_synced_from_tree
        ):
          from scenarios.grandmasters import sync_goddess_levels_from_tree
          sync_goddess_levels_from_tree()
        non_match_count = 0
      device_action.flush_screenshot_cache()
      debug(f"Bot version: {VERSION}")

      action = Action()
      state_obj = collect_main_state()

      if not validate_turn(state_obj):
        info("Couldn't read turn text correctly, retrying to avoid unnecessary races. If this keeps happening please report it.")
        continue

      on_progress(state_obj)

      check_configured_bot_stop(state_obj)

      action["scroll_to_top_wanted"] = False
      if state_obj["turn"] == "Race Day":
        # Race Day skips strategy.decide — still fire GM wisdom first when policy says so
        # (esp. Late Dec goal→GM race, and Finale Grand Masters Race red burst).
        from scenarios.gm_calendar import is_finale
        if constants.SCENARIO_NAME == "grandmasters" and is_finale(state_obj.get("year", "")):
          state_obj["gm_finals_race_available"] = bool(
            device_action.locate(
              "assets/grandmasters/gm_finals_race_btn.png",
              min_search_time=get_secs(0.4),
              region_ltrb=constants.SCREEN_BOTTOM_BBOX,
            )
          )
        _try_activate_gm_wisdom(state_obj, context="race_day")
        # Finale: prefer dedicated GM finals pipeline after wisdom.
        if (
          constants.SCENARIO_NAME == "grandmasters"
          and is_finale(state_obj.get("year", ""))
          and state_obj.get("gm_finals_race_available")
        ):
          from scenarios.grandmasters import grandmasters_race_function
          info("Finale Grand Masters Race — entering after wisdom check.")
          grandmasters_race_function()
          record_and_finalize_turn(state_obj, action)
          continue
        action.func = "do_race"
        action["is_race_day"] = True
        action["year"] = state_obj["year"]
        info(f"Race Day")
        if action.run(dry_run_turn):
          record_and_finalize_turn(state_obj, action)
          continue
        else:
          action.func = None
          del action.options["is_race_day"]
          del action.options["year"]

      if config.PRIORITIZE_MISSIONS_OVER_G1 and config.DO_MISSION_RACES_IF_POSSIBLE and state_obj["race_mission_available"]:
        debug(f"Mission race logic entered with priority.")
        action.func = "do_race"
        action["race_name"] = "any"
        action["race_image_path"] = "assets/ui/match_track.png"
        action["race_mission_available"] = True
        buy_skill(state_obj, action_count, race_check=True)
        if action.run(dry_run_turn):
          record_and_finalize_turn(state_obj, action)
          continue
        else:
          action.func = None
          action.options.pop("race_name", None)
          action.options.pop("race_image_path", None)
          action.options.pop("race_mission_available", None)

      # check and do scheduled races. Dirty version, should be cleaned up.
      action = strategy.check_scheduled_races(state_obj, action)
      if "race_name" in action.options:
        action.func = "do_race"
        debug(f"Taking action: {action.func}")
        buy_skill(state_obj, action_count, race_check=True)
        if action.run(dry_run_turn):
          record_and_finalize_turn(state_obj, action)
          continue
        else:
          action.func = None
          action.options.pop("race_name", None)
          action.options.pop("race_image_path", None)

      if (not config.PRIORITIZE_MISSIONS_OVER_G1) and config.DO_MISSION_RACES_IF_POSSIBLE and state_obj["race_mission_available"]:
        debug(f"Mission race logic entered.")
        action.func = "do_race"
        action["race_name"] = "any"
        action["race_image_path"] = "assets/ui/match_track.png"
        action["prioritize_missions_over_g1"] = config.PRIORITIZE_MISSIONS_OVER_G1
        action["race_mission_available"] = True
        buy_skill(state_obj, action_count, race_check=True)
        if action.run(dry_run_turn):
          record_and_finalize_turn(state_obj, action)
          continue
        else:
          action.func = None
          action.options.pop("race_name", None)
          action.options.pop("race_image_path", None)
          action.options.pop("race_mission_available", None)

      # check and do goal races. Dirty version, should be cleaned up.
      if not "Achieved" in state_obj["criteria"]:
        action = strategy.decide_race_for_goal(state_obj, action)
        if action.func == "do_race":
          debug(f"Taking action: {action.func}")
          buy_skill(state_obj, action_count, race_check=True)
          if action.run(dry_run_turn):
            record_and_finalize_turn(state_obj, action)
            continue
          else:
            action.func = None

      training_function_name = strategy.get_training_template(state_obj)['training_function']

      state_obj = collect_training_state(state_obj, training_function_name)
      if state_obj["training_locked"]:
        state_obj = collect_training_state(state_obj, training_function_name, check_stat_gains=True)

      if not state_obj.get("training_results", False):
        info("Couldn't collect training state, retrying turn from top.")
        continue
      # go to skill buy function every turn, conditions are handled inside the function.
      buy_skill(state_obj, action_count)

      log_encoded(f"{state_obj}", "Encoded state: ")
      debug(f"State: {state_obj}")

      action = strategy.decide(state_obj, action)

      # Grand Masters two-pass: absorb wisdom, then rescan trainings under the burst.
      if constants.SCENARIO_NAME == "grandmasters" and isinstance(action, Action):
        gm_now = state_obj.get("gm") or {}
        pending_now = gm_now.get("wisdom_pending")
        ready_now = bool(
          pending_now
          or gm_now.get("wisdom_button_visible")
          or gm_run_state.wisdom_ready_latched
          or gm_run_state.just_acquired_wisdom
        )
        rest_with_red = action.func in ("do_rest", "do_recreation") and pending_now == "red"
        force_absorb = bool(
          action.options.get("gm_activate_wisdom")
          or rest_with_red
          or gm_run_state.just_acquired_wisdom
        )
        if ready_now or force_absorb:
          absorbed = _try_activate_gm_wisdom(
            state_obj, context="training", force=force_absorb
          )
          if absorbed:
            from core.state import get_energy_level
            sleep(0.6)
            device_action.flush_screenshot_cache()
            energy, max_energy = get_energy_level()
            state_obj["energy_level"] = energy
            state_obj["max_energy"] = max_energy
            state_obj = collect_training_state(state_obj, training_function_name)
            if state_obj.get("gm"):
              state_obj["gm"]["goddess_levels"] = gm_run_state.goddess_levels()
              state_obj["gm"]["burst_active"] = gm_run_state.burst_active
            action = Action()
            action = strategy.decide(state_obj, action)
            if (
              action.func == "do_rest"
              and gm_run_state.burst_active == "red"
              and state_obj.get("energy_level", 0) >= config.SKIP_TRAINING_ENERGY
            ):
              action.func = "do_training"
              debug("GM cancelled rest after red burst energy restore.")

      if constants.SCENARIO_NAME == "grandmasters":
        from scenarios.gm_calendar import is_finale
        if is_finale(state_obj.get("year", "")):
          cal_turn = ((state_obj.get("gm") or {}).get("calendar") or {}).get("finale_turn")
          if isinstance(cal_turn, int):
            gm_run_state.finale_turns_seen = cal_turn
          else:
            gm_run_state.finale_turns_seen += 1
        gm_run_state.tick_passion()
        gm_run_state.save(state_obj.get("year", ""))

      if isinstance(action, dict):
        error(f"Strategy returned an invalid action. Please report this line. Returned structure: {action}")
      elif action.func == "no_action":
        info("State is invalid, retrying...")
        debug(f"State: {state_obj}")
      elif action.func == "skip_turn":
        warning("##############################################################################")
        warning("No more actions remaining in available_actions. Skipping turn by training wit.")
        warning("##############################################################################")
        action.run(dry_run_turn)
        record_and_finalize_turn(state_obj, action)
        continue
      else:
        debug(f"Taking action: {action.func}")

        # go to skill buy function if we come across a do_race function, conditions are handled in buy_skill
        if action.func == "do_race":
          buy_skill(state_obj, action_count, race_check=True)

        if not action.run(dry_run_turn):
          if action.available_actions:  # Check if the list is not empty
            action.available_actions.pop(0)
          else:
            warning("##############################################################################")
            warning("No more actions remaining in available_actions. Skipping turn by training wit.")
            warning("##############################################################################")
            action.func="skip_turn"
            action.run(dry_run_turn)
            record_and_finalize_turn(state_obj, action)
            continue

          if action.options.get("race_mission_available") and action.func == "do_race":
            info(f"Couldn't match race mission to aptitudes, trying next action.")
          else:
            info(f"Action {action.func} failed, trying other actions.")
          debug(f"Available actions: {action.available_actions}")

          for function_name in action.available_actions:
            sleep(1)
            debug(f"Trying action: {function_name}")
            action.func = function_name
            # go to skill buy function if we come across a do_race function, conditions are handled in buy_skill
            if action.func == "do_race":
              buy_skill(state_obj, action_count, race_check=True)
            if action.run(dry_run_turn):
              break
            debug(f"Action {function_name} failed, trying other actions.")

          warning("##############################################################################")
          warning("No more actions remaining in available_actions. Skipping turn by training wit.")
          warning("##############################################################################")
          action.func="skip_turn"
          action.run(dry_run_turn)

        record_and_finalize_turn(state_obj, action)
        continue

  except BotStopException as e:
    info(f"{e}")
    return

def record_and_finalize_turn(state_obj, action):
  global last_state, action_count
  user_info_block(state_obj, last_state, action)
  record_turn(state_obj, last_state, action)
  last_state = state_obj

  action_count += 1
  if LIMIT_TURNS > 0:
    if action_count >= LIMIT_TURNS:
      info(f"Completed {action_count} actions, stopping bot as requested.")
      device_action.stop_bot(StopReason.FINISHED, f"assets/notifications/{config.SUCCESS_NOTIFICATION}", volume = config.NOTIFICATION_VOLUME)

def validate_turn(state):
  if state["turn"] == -1:
    return False
  return True

def check_configured_bot_stop(state):
  def bot_stop_func():
    device_action.stop_bot(StopReason.FINISHED, f"assets/notifications/{config.SUCCESS_NOTIFICATION}", volume = config.NOTIFICATION_VOLUME)

  for turn in config.STOP_AT_TURNS:
    if state["year"] in turn:
      if "Finale Underway" in turn:
        finale_type = turn.split(" ")[2]
        debug(f"check_configured_bot_stop {turn} {finale_type} {state['criteria']} {state['turn']}")
        if finale_type in state["criteria"] and state["turn"] == "Race Day":
          bot_stop_func()
      else:
        debug(f"check_configured_bot_stop {turn} { state['year']}")
        bot_stop_func()
