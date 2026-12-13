"""Grand Masters screen I/O and year-end race helpers."""

from __future__ import annotations

import os

import utils.constants as constants
import utils.device_action_wrapper as device_action
from core.recognizer import find_color_of_pixel, closest_color
from scenarios.gm_state import empty_gm_dict, empty_slot, gm_run_state
from scenarios import gm_policy, gm_tree
from utils.log import debug, info, warning
from utils.tools import get_secs, sleep

ASSET_DIR = "assets/grandmasters"

GM_TEMPLATES = {
  # Lobby insight tree (normal vs wisdom-ready). Filenames keep user's "whisdom" spelling.
  "insight_tree_btn": f"{ASSET_DIR}/insight_tree_btn.png",
  "insight_tree_wisdom_ready_btn": f"{ASSET_DIR}/insight_tree_whisdom_ready_btn.png",
  "insight_tree_wisdom_ready_banner": f"{ASSET_DIR}/insight_tree_wisdom_ready_banner.png",
  # Wisdom Acquired popup (appears when the tree first fills).
  "wisdom_acquired_popup_name": f"{ASSET_DIR}/whisdom_acquired_popup_name.png",
  "wisdom_acquired_popup_confirm_btn": f"{ASSET_DIR}/whisdom_acquired_popup_confirm_btn.png",
  "wisdom_acquired_popup_close_btn": f"{ASSET_DIR}/whisdom_acquired_popup_close_btn.png",
  # Insight Tree screen absorb / close.
  "insight_tree_absorb_btn_active": f"{ASSET_DIR}/insight_tree_absorb_btn_active.png",
  "insight_tree_absorb_btn_inactive": f"{ASSET_DIR}/insight_tree_absorb_btn_inactive.png",
  "insight_tree_close_btn": f"{ASSET_DIR}/insight_tree_close_btn.png",
  "burst_confirm_btn": f"{ASSET_DIR}/burst_confirm_btn.png",
  # Burst-active indicators on training (after absorb, that turn).
  "burst_active_red": f"{ASSET_DIR}/burst_active_red.png",
  "burst_active_blue": f"{ASSET_DIR}/burst_active_blue.png",
  "burst_active_yellow": f"{ASSET_DIR}/burst_active_yellow.png",
  "training_lv6_badge": f"{ASSET_DIR}/training_lv6_badge.png",
  # Races
  # NOTE: do NOT use a generic "Race!" / Race Day crop — that matches normal career goal races.
  # Only year-end GM races (Grow-up / WBC / SWBC) and the finals banner are GM-specific.
  "gm_race_grow_up": f"{ASSET_DIR}/gm_race_grow_up.png",
  "gm_race_wbc": f"{ASSET_DIR}/gm_race_wbc.png",
  "gm_race_swbc": f"{ASSET_DIR}/gm_race_swbc.png",
  "gm_finals_race_btn": f"{ASSET_DIR}/gm_finals_race_btn.png",
  "gm_race_result_next": f"{ASSET_DIR}/gm_race_result_next.png",
  "gm_finale_timer": f"{ASSET_DIR}/gm_finale_timer.png",
  "gm_skill_goddess_choice": f"{ASSET_DIR}/gm_skill_goddess_choice.png",
  # Ancestors
  "ancestors_icon": f"{ASSET_DIR}/ancestors_icon.png",
  "ancestors_passion_icon": f"{ASSET_DIR}/ancestors_passion_icon.png",
  "ancestors_event": f"{ASSET_DIR}/ancestors_event.png",
  "ancestors_date_btn": f"{ASSET_DIR}/ancestors_date_btn.png",
  "ancestors_fragment_choice_event": f"{ASSET_DIR}/ancestors_fragment_choice_event.png",
  "ancestors_date4_choice_event": f"{ASSET_DIR}/ancestors_date4_choice_event.png",
  "table_slot_empty": f"{ASSET_DIR}/table_slot_empty.png",
  "frag_x2_badge": f"{ASSET_DIR}/frag_x2_badge.png",
}

def _asset_exists(path):
  return os.path.isfile(path)


def _safe_locate(path, **kwargs):
  if not _asset_exists(path):
    return None
  return device_action.locate(path, **kwargs)


def _safe_match(path, screenshot, threshold=0.8):
  if not _asset_exists(path):
    return []
  matches = device_action.match_template(path, screenshot, threshold)
  if matches is None:
    return []
  return list(matches)


def _as_rgb_list(color):
  """Normalize screenshot pixel / array samples to a flat [r,g,b] or [b,g,r] list."""
  import numpy as np
  if color is None:
    return [0, 0, 0]
  arr = np.asarray(color).reshape(-1)
  if arr.size < 3:
    return [0, 0, 0]
  return [int(arr[0]), int(arr[1]), int(arr[2])]


def _match_found(matches):
  return matches is not None and len(matches) > 0


def _sample_fragment_color_from_image(img, px, py, radius=None):
  """Average colorful ring pixels around (px, py) in an RGB screenshot (skip white icon cores)."""
  import numpy as np
  radius = radius if radius is not None else getattr(constants, "GM_FRAGMENT_SAMPLE_RADIUS", 14)
  if img is None or getattr(img, "size", 0) == 0:
    return [0, 0, 0]
  h, w = img.shape[:2]
  samples = []
  for ang in range(0, 360, 15):
    rad = np.deg2rad(ang)
    sx = int(round(px + radius * np.cos(rad)))
    sy = int(round(py + radius * np.sin(rad)))
    if 0 <= sy < h and 0 <= sx < w:
      pix = img[sy, sx]
      mx, mn = int(np.max(pix)), int(np.min(pix))
      if mx - mn > 25 and 40 < mx < 250:
        samples.append(_as_rgb_list(pix))
  if not samples:
    if 0 <= py < h and 0 <= px < w:
      return _as_rgb_list(img[py, px])
    return [0, 0, 0]
  mean = np.mean(np.asarray(samples, dtype=np.float64), axis=0)
  return [int(v) for v in mean]


def _sample_fragment_color(px, py, radius=None):
  """Ring-sample at absolute screen coords via a small live screenshot."""
  radius = radius if radius is not None else getattr(constants, "GM_FRAGMENT_SAMPLE_RADIUS", 14)
  left = max(0, px - radius - 1)
  top = max(0, py - radius - 1)
  size = (radius + 1) * 2 + 1
  patch = device_action.screenshot(region_xywh=(left, top, size, size))
  if patch is None or getattr(patch, "size", 0) == 0:
    return _as_rgb_list(find_color_of_pixel((px, py, px, py)))
  return _sample_fragment_color_from_image(patch, px - left, py - top, radius=radius)


def _classify_fragment_color(rgb):
  """
  Classify fragment jewel color from an RGB sample.
  HSV is far more stable than RGB nearest-neighbor for R/B/Y vs empty grey.
  Training-type icons are ignored — only the jewel tint matters for GM policy.
  """
  import cv2
  import numpy as np
  rgb = _as_rgb_list(rgb)
  hsv = cv2.cvtColor(np.uint8([[rgb]]), cv2.COLOR_RGB2HSV)[0, 0]
  h, s, v = int(hsv[0]), int(hsv[1]), int(hsv[2])
  # Empty / grey placeholders: low saturation.
  if s < 45:
    return "empty"
  # OpenCV hue is 0–180.
  if h <= 12 or h >= 160:
    return "red"
  if 13 <= h <= 45:
    return "yellow"
  if 85 <= h <= 140:
    return "blue"
  # Fallback to calibrated RGB references if hue is ambiguous.
  name = closest_color(getattr(constants, "GM_FRAGMENT_COLORS", {}), rgb)
  return name if name in ("red", "blue", "yellow", "empty") else "empty"


def read_fragment_table(screenshot=None):
  """Read 8-slot fragment colors via calibrated ring samples on the lobby strip."""
  table = []
  points = getattr(constants, "GM_FRAGMENT_TABLE_SLOT_POINTS", [])
  origin_x = constants.GAME_WINDOW_BBOX[0]
  origin_y = constants.GAME_WINDOW_BBOX[1]
  for i in range(8):
    slot = empty_slot()
    if i >= len(points):
      table.append(slot)
      continue
    px, py = points[i]
    if screenshot is not None:
      rgb = _sample_fragment_color_from_image(screenshot, px - origin_x, py - origin_y)
    else:
      rgb = _sample_fragment_color(px, py)
    name = _classify_fragment_color(rgb)
    if name in ("red", "blue", "yellow"):
      slot["filled"] = True
      slot["color"] = name
    table.append(slot)
  return table


def _parse_goddess_level_text(text):
  """Parse Insight Tree status under a portrait: 'Unobtained' / 'Lvl N' / 'MAX'."""
  import re
  if not text:
    return None
  cleaned = str(text).strip().lower().replace(" ", "")
  if "unobtain" in cleaned:
    return 0
  # Lvl 5 shows a gold MAX label under the pill — treat as 5 even if digit OCR fails.
  if "max" in cleaned:
    return 5
  # Require explicit Lvl/Lv prefix — bare digits from OCR noise caused false R1/B1.
  match = re.search(r"lvl?(\d+)", cleaned)
  if match:
    return min(5, int(match.group(1)))
  return None


def _tree_goddess_ui_visible(screenshot):
  """True when Insight Tree goddess status row is on screen."""
  for key in (
    "goddess_lv_pip_unlit.png",
    "goddess_yellow_portrait.png",
    "goddess_red_portrait.png",
    "goddess_blue_portrait.png",
  ):
    path = f"{ASSET_DIR}/{key}"
    if _match_found(_safe_match(path, screenshot, 0.7)):
      return True
  return False


def _goddess_status_regions(screenshot):
  """
  Locate status pills under each goddess portrait (resolution-safe).
  Falls back to calibrated absolute regions when a portrait is missing.
  """
  portrait_templates = {
    "yellow": f"{ASSET_DIR}/goddess_yellow_portrait.png",
    "red": f"{ASSET_DIR}/goddess_red_portrait.png",
    "blue": f"{ASSET_DIR}/goddess_blue_portrait.png",
  }
  regions = {}
  for color, path in portrait_templates.items():
    matches = _safe_match(path, screenshot, 0.7)
    if not _match_found(matches):
      continue
    x, y, w, h = matches[0]
    # Pill sits just under the portrait; taller box also catches gold "MAX" under Lvl 5.
    regions[color] = (max(0, x + w // 2 - 60), max(0, y + h - 10), 120, 64)
  fallback = getattr(constants, "GM_GODDESS_STATUS_REGIONS", {})
  for color, region in fallback.items():
    regions.setdefault(color, region)
  return regions


def _pil_from_enhanced(enhanced):
  from PIL import Image
  import numpy as np
  if enhanced is None:
    return None
  if isinstance(enhanced, Image.Image):
    return enhanced
  if hasattr(enhanced, "shape"):
    if len(enhanced.shape) == 2:
      return Image.fromarray(enhanced)
    return Image.fromarray(np.asarray(enhanced))
  return None


def _ocr_goddess_level_crop(crop):
  """OCR a status-pill crop to 0 (Unobtained) or Lvl N. Never trust Lvl1 template alone."""
  from PIL import Image
  from utils.screenshot import enhance_image_for_ocr
  from core.ocr import extract_text, extract_number

  if crop is None or getattr(crop, "size", 0) == 0:
    return None

  unlit = f"{ASSET_DIR}/goddess_lv_pip_unlit.png"
  if _asset_exists(unlit) and _match_found(_safe_match(unlit, crop, 0.8)):
    return 0

  # Live screenshots are RGB; enhance_image_for_ocr expects RGB.
  rgb = crop
  candidates = []
  try:
    candidates.append(extract_text(Image.fromarray(rgb), allowlist="LvlUnobtainedMAX0123456789 ") or "")
  except Exception:
    pass

  for factor, thr in ((4, None), (5, None), (4, 200), (5, 180)):
    try:
      enhanced = enhance_image_for_ocr(rgb, resize_factor=factor, binarize_threshold=thr)
      pil = _pil_from_enhanced(enhanced)
      if pil is None:
        continue
      candidates.append(extract_text(pil, allowlist="LvlUnobtainedMAX0123456789 ") or "")
    except Exception:
      continue

  # Digit-only pass on the right half of the pill (Lvl often OCR'd without the number).
  try:
    dig = rgb[:, rgb.shape[1] // 2 :]
    for factor in (5, 6, 8):
      enhanced = enhance_image_for_ocr(dig, resize_factor=factor, binarize_threshold=None)
      pil = _pil_from_enhanced(enhanced)
      if pil is None:
        continue
      num = extract_number(pil, allowlist="12345", threshold=0.4)
      if isinstance(num, int) and 1 <= num <= 5:
        candidates.append(f"Lvl {num}")
        break
      text = extract_text(pil, allowlist="12345", use_recognize=True) or ""
      parsed = _parse_goddess_level_text(f"Lvl {text}")
      if parsed is not None:
        candidates.append(f"Lvl {parsed}")
        break
  except Exception:
    pass

  for text in candidates:
    parsed = _parse_goddess_level_text(text)
    if parsed is not None:
      return parsed
  # If we only saw "Lvl" / "Lv", still try a whole-pill digit OCR.
  try:
    enhanced = enhance_image_for_ocr(rgb, resize_factor=6, binarize_threshold=None)
    pil = _pil_from_enhanced(enhanced)
    if pil is not None:
      num = extract_number(pil, allowlist="12345", threshold=0.35)
      if isinstance(num, int) and 1 <= num <= 5:
        return num
  except Exception:
    pass
  return None


def _read_goddess_level_in_region(screenshot, region_xywh):
  """Read Unobtained / Lvl N from a status region. Do NOT use Lvl1 template (matches Lvl2+)."""
  x, y, w, h = region_xywh
  if screenshot is None or y + h > screenshot.shape[0] or x + w > screenshot.shape[1]:
    return None
  if x < 0 or y < 0:
    return None
  crop = screenshot[y : y + h, x : x + w]
  try:
    return _ocr_goddess_level_crop(crop)
  except Exception as e:
    debug(f"Goddess level OCR failed for region {region_xywh}: {e}")
    return None


def read_goddess_levels(screenshot=None, allow_tracked_fallback=True):
  """
  Read goddess levels from Insight Tree status text (Unobtained / Lvl N).
  Lobby has no level row — falls back to gm_run_state.bursts_by_color.
  """
  tracked = gm_run_state.goddess_levels()
  if not getattr(constants, "GM_GODDESS_LEVELS_CALIBRATED", False):
    return tracked if allow_tracked_fallback else {"red": 0, "blue": 0, "yellow": 0}

  if screenshot is None:
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)

  if not _tree_goddess_ui_visible(screenshot):
    return tracked if allow_tracked_fallback else {"red": 0, "blue": 0, "yellow": 0}

  regions = _goddess_status_regions(screenshot)
  # Start empty when reading from screen — don't keep stale tracked 1s if OCR fails partially.
  levels = {"red": None, "blue": None, "yellow": None}
  for goddess, region in regions.items():
    value = _read_goddess_level_in_region(screenshot, region)
    if value is not None:
      levels[goddess] = value

  out = dict(tracked)
  for goddess, value in levels.items():
    if value is not None:
      out[goddess] = value
  return out


def read_wisdom_pending(screenshot=None, table=None):
  """
  Global EN: wisdom-ready is shown as a relabeled Insight Tree button
  ("Wisdom Ready"), not a per-color absorb button on the lobby.
  Color comes from the full Insight Tree projection.
  """
  if screenshot is None:
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)

  ready = _match_found(_safe_match(GM_TEMPLATES["insight_tree_wisdom_ready_btn"], screenshot, threshold=0.72))
  if not ready:
    ready = _match_found(_safe_match(GM_TEMPLATES["insight_tree_wisdom_ready_banner"], screenshot, threshold=0.7))
  popup = _match_found(_safe_match(GM_TEMPLATES["wisdom_acquired_popup_name"], screenshot, threshold=0.75))
  if not ready:
    try:
      from core.ocr import extract_text
      from utils.screenshot import enhanced_screenshot
      banner = enhanced_screenshot(constants.SCREEN_BOTTOM_REGION)
      banner_text = (extract_text(banner) or "").lower().replace("whisdom", "wisdom")
      if "wisdom ready" in banner_text or "ready" in banner_text:
        ready = True
        debug(f"Wisdom Ready via OCR: {banner_text!r}")
    except Exception:
      pass
  if not ready and gm_run_state.wisdom_ready_latched:
    ready = True
    debug("Wisdom Ready latched from acquired popup; treating as pending.")
  if not ready and not popup:
    return None, False

  projected = gm_tree.projected_burst_color(table) if table is not None else "unknown"
  if projected in ("red", "blue", "yellow"):
    return projected, True
  # Tree full but projection tied/unknown — still mark pending so policy can act.
  return projected if projected != "unknown" else "unknown", True


def _scan_patch_for_fragment(patch):
  """HSV-vote a screenshot patch for jewel color + x2 badge."""
  result = {"color": None, "type": None, "double": False}
  if patch is None or getattr(patch, "size", 0) == 0:
    return result
  h, w = patch.shape[:2]
  votes = {"red": 0, "blue": 0, "yellow": 0}
  step = 6
  for y in range(2, h - 2, step):
    for x in range(2, w - 2, step):
      name = _classify_fragment_color(_as_rgb_list(patch[y, x]))
      if name in votes:
        votes[name] += 1
  best = max(votes, key=votes.get)
  if votes[best] >= 4:
    result["color"] = best
  if _match_found(_safe_match(GM_TEMPLATES["frag_x2_badge"], patch, 0.68)):
    result["double"] = True
  return result


def read_option_fragment_for_training(training_name, screenshot=None):
  """
  Fragment preview near a training button.
  Color (R/B/Y) and x2 matter for policy; training-type icon is ignored.
  """
  result = {"color": None, "type": None, "double": False}
  mouse = constants.TRAINING_BUTTON_POSITIONS.get(training_name)
  if not mouse:
    return result
  search = getattr(constants, "GM_OPTION_FRAGMENT_SEARCH", {"ox": -50, "oy": -130, "w": 100, "h": 140})
  left = int(mouse[0] + search["ox"])
  top = int(mouse[1] + search["oy"])
  width, height = int(search["w"]), int(search["h"])
  try:
    crop = device_action.screenshot(region_xywh=(left, top, width, height))
  except Exception:
    crop = None
  scanned = _scan_patch_for_fragment(crop)
  if scanned.get("color"):
    return scanned

  # Fallback: ring-sample the old offset point.
  offsets = getattr(constants, "GM_OPTION_FRAGMENT_OFFSETS", {})
  ox, oy = offsets.get(training_name, (-40, -90))
  px, py = mouse[0] + ox, mouse[1] + oy
  rgb = _sample_fragment_color(px, py)
  name = _classify_fragment_color(rgb)
  if name in ("red", "blue", "yellow"):
    result["color"] = name
  result["double"] = bool(scanned.get("double"))
  return result


def read_lobby_action_fragments(screenshot=None):
  """Best-effort jewels on Rest / Recreation lobby buttons."""
  out = {
    "rest": {"color": None, "type": None, "double": False},
    "recreation": {"color": None, "type": None, "double": False},
  }
  for action, path in (
    ("rest", "assets/buttons/rest_btn.png"),
    ("recreation", "assets/buttons/recreation_btn.png"),
  ):
    pos = device_action.locate(path, min_search_time=get_secs(0.2), region_ltrb=constants.SCREEN_BOTTOM_BBOX)
    if not pos:
      continue
    left, top = int(pos[0] - 50), int(pos[1] - 90)
    try:
      crop = device_action.screenshot(region_xywh=(left, top, 100, 90))
    except Exception:
      continue
    out[action] = _scan_patch_for_fragment(crop)
  return out


def read_burst_active(screenshot=None):
  """Lobby 'Active Bonuses' tint / training Lv6 red ring."""
  if screenshot is None:
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
  for color in ("red", "blue", "yellow"):
    path = GM_TEMPLATES.get(f"burst_active_{color}")
    if path and _match_found(_safe_match(path, screenshot, 0.78)):
      return color
  if _match_found(_safe_match(GM_TEMPLATES["training_lv6_badge"], screenshot, 0.75)):
    return "red"
  return gm_run_state.burst_active


def read_ancestors_on_training(support_data, screenshot=None, threshold=0.8):
  """Detect Ancestors card presence using ancestors_icon near friend supports."""
  if not _asset_exists(GM_TEMPLATES["ancestors_icon"]):
    return 0
  if screenshot is None:
    if constants.SCENARIO_NAME == "grandmasters":
      region_xywh = constants.GM_SUPPORT_CARD_ICON_REGION
    else:
      region_xywh = constants.SUPPORT_CARD_ICON_REGION
    screenshot = device_action.screenshot(region_xywh=region_xywh)
  matches = _safe_match(GM_TEMPLATES["ancestors_icon"], screenshot, threshold)
  return 1 if _match_found(matches) else 0


def read_ancestors_passion(screenshot=None):
  if not _asset_exists(GM_TEMPLATES["ancestors_passion_icon"]):
    return False
  if screenshot is None:
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
  return _match_found(_safe_match(GM_TEMPLATES["ancestors_passion_icon"], screenshot, 0.75))


def _majority_fragment_color(table):
  """Most common filled fragment color, or None if empty/tie."""
  counts = {"red": 0, "blue": 0, "yellow": 0}
  for slot in table or []:
    if isinstance(slot, dict) and slot.get("filled") and slot.get("color") in counts:
      counts[slot["color"]] += 1
  best = max(counts.values()) if counts else 0
  if best <= 0:
    return None
  leaders = [c for c, n in counts.items() if n == best]
  return leaders[0] if len(leaders) == 1 else None


def _resolve_pending_color(projected, table):
  """Pick pending wisdom color without a hard-coded blue default."""
  if projected in ("red", "blue", "yellow"):
    return projected
  majority = _majority_fragment_color(table)
  if majority:
    debug(f"Wisdom ready, projection unknown/tie; using majority fragment color {majority}.")
    return majority
  debug("Wisdom ready, projection unknown/tie and no majority; pending=unknown.")
  return "unknown"


def collect_gm_state(state_object, training_results=None):
  """Populate state_object['gm'] from the screen (shadow-safe when assets missing)."""
  gm = empty_gm_dict()
  step = "init"
  try:
    step = "screenshot"
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
    step = "fragment_table"
    gm["table"] = read_fragment_table(screenshot)
    step = "goddess_levels"
    levels = read_goddess_levels(screenshot)
    if _tree_goddess_ui_visible(screenshot):
      gm_run_state.sync_goddess_levels(levels)
    gm["goddess_levels"] = levels
    gm["projected_color"] = gm_tree.projected_burst_color(gm["table"])
    gm["fragment_count"] = gm_tree.fragment_count(gm["table"])
    step = "wisdom_pending"
    pending, visible = read_wisdom_pending(screenshot, table=gm["table"])
    # Ready button / acquired popup means the tree is full even if slot pixels misread.
    if visible and gm["fragment_count"] < 8:
      gm["fragment_count"] = 8
    if visible:
      if pending in ("red", "blue", "yellow"):
        gm["wisdom_pending"] = pending
      else:
        gm["wisdom_pending"] = _resolve_pending_color(gm["projected_color"], gm["table"])
      if gm["wisdom_pending"] not in ("red", "blue", "yellow") and gm_run_state.last_wisdom_pending:
        gm["wisdom_pending"] = gm_run_state.last_wisdom_pending
      gm_run_state.wisdom_ready_latched = True
    else:
      gm["wisdom_pending"] = None
    gm["wisdom_button_visible"] = visible
    next_slot = gm_tree.critical_slot_index(gm["table"])
    gm["slot_next"] = next_slot if next_slot else 9

    step = "ancestors_passion"
    passion = read_ancestors_passion(screenshot)
    if passion and gm_run_state.passion_turns_left <= 0:
      gm_run_state.start_passion()
    gm["ancestors"]["passion"] = bool(passion) or gm_run_state.passion_turns_left > 0
    gm["ancestors"]["passion_turns_left_est"] = gm_run_state.passion_turns_left
    gm["ancestors"]["dates_done"] = gm_run_state.dates_done
    gm["ancestors"]["first_clicked"] = gm_run_state.first_ancestors_click
    gm["ancestors"]["date_available"] = bool(state_object.get("date_event_available"))

    step = "option_fragments"
    present_on = []
    option_fragments = gm["option_fragments"]
    if training_results:
      for name, td in training_results.items():
        frag = td.get("gm_fragment")
        if not isinstance(frag, dict):
          frag = read_option_fragment_for_training(name)
        option_fragments[name] = frag
        if td.get("ancestors"):
          present_on.append(name)
          gm_run_state.first_ancestors_click = True
          # Bond color from that training's friend friendship bars.
          levels = td.get("friendship_levels") or td.get("total_friendship_levels") or {}
          for bond in ("max", "yellow", "green", "blue", "gray"):
            if int(levels.get(bond, 0) or 0) > 0:
              gm["ancestors"]["bond_level"] = bond
              break
      # Rest/recreation jewels are on the lobby, not the training screen.
    lobby_frags = read_lobby_action_fragments(screenshot)
    for key in ("rest", "recreation"):
      scanned = lobby_frags.get(key)
      if isinstance(scanned, dict) and scanned.get("color"):
        option_fragments[key] = scanned
    gm["option_fragments"] = option_fragments
    gm["ancestors"]["present_on"] = present_on
    gm["ancestors"]["first_clicked"] = gm_run_state.first_ancestors_click

    step = "burst_active"
    burst = read_burst_active(screenshot)
    gm["burst_active"] = burst
    if burst:
      gm_run_state.burst_active = burst

    step = "enrich"
    gm_run_state.note_wisdom_pending(gm.get("wisdom_pending"))
    state_object["gm"] = gm
    gm_policy.enrich_gm_for_policy(state_object, gm_run_state)
    gm_run_state.save(state_object.get("year", ""))
    debug(
      f"GM state: pending={gm.get('wisdom_pending')} levels={gm.get('goddess_levels')} "
      f"frags={gm.get('fragment_count')} projected={gm.get('projected_color')} "
      f"target={gm.get('target_color')} burst={gm.get('burst_active')} "
      f"calendar={gm.get('calendar')}"
    )
  except Exception as e:
    import traceback
    warning(f"collect_gm_state failed at {step}: {e}")
    debug(traceback.format_exc())
    state_object["gm"] = gm
    try:
      gm_policy.enrich_gm_for_policy(state_object, gm_run_state)
    except Exception:
      pass
  return state_object


def _open_insight_tree(prefer_confirm_popup=True):
  """Open the Insight Tree from lobby (or Wisdom Acquired popup)."""
  # Popup path: Confirm opens the tree directly.
  if prefer_confirm_popup and _safe_locate(
    GM_TEMPLATES["wisdom_acquired_popup_name"], min_search_time=get_secs(0.5)
  ):
    if device_action.locate_and_click(
      GM_TEMPLATES["wisdom_acquired_popup_confirm_btn"], min_search_time=get_secs(1)
    ):
      sleep(0.75)
      return True

  # Lobby path: "Wisdom Ready" Insight Tree button.
  for ready_path in (
    GM_TEMPLATES["insight_tree_wisdom_ready_banner"],
    GM_TEMPLATES["insight_tree_wisdom_ready_btn"],
  ):
    if _asset_exists(ready_path) and device_action.locate_and_click(ready_path, min_search_time=get_secs(0.8)):
      sleep(0.75)
      return True

  # Fallback: normal Insight Tree button.
  if device_action.locate_and_click(
    GM_TEMPLATES["insight_tree_btn"], min_search_time=get_secs(1)
  ) if _asset_exists(GM_TEMPLATES["insight_tree_btn"]) else False:
    sleep(0.75)
    return True
  return False


def _open_insight_tree_for_absorb():
  """Open the Insight Tree from lobby or Wisdom Acquired popup for absorb."""
  return _open_insight_tree(prefer_confirm_popup=True)


def sync_goddess_levels_from_tree(force=False):
  """
  Open Insight Tree, read Unobtained/Lvl N under portraits, close.
  Needed after mid-career bot relaunch — lobby does not show goddess levels.
  """
  if gm_run_state.levels_synced_from_tree and not force:
    return gm_run_state.goddess_levels()
  if gm_run_state.levels_sync_attempts >= 3 and not force:
    return gm_run_state.goddess_levels()

  gm_run_state.levels_sync_attempts += 1
  info("Opening Insight Tree to sync goddess levels...")
  if not _open_insight_tree(prefer_confirm_popup=True):
    warning("Could not open Insight Tree to sync goddess levels.")
    return gm_run_state.goddess_levels()

  screen_levels = None
  for _ in range(8):
    device_action.flush_screenshot_cache()
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
    if _tree_goddess_ui_visible(screenshot):
      screen_levels = read_goddess_levels(screenshot, allow_tracked_fallback=False)
      break
    sleep(0.35)

  tree_shot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
  absorb_ready = _match_found(_safe_match(GM_TEMPLATES["insight_tree_absorb_btn_active"], tree_shot, 0.75))
  if absorb_ready:
    gm_run_state.wisdom_ready_latched = True
    info("Insight Tree has Absorb ready — leaving it for wisdom activation (not closing as a no-op).")
  if screen_levels is not None and _tree_goddess_ui_visible(tree_shot):
    gm_run_state.sync_goddess_levels(screen_levels)
    gm_run_state.levels_synced_from_tree = True
    info(
      f"Goddess levels synced from tree: "
      f"R{screen_levels.get('red', 0)}/B{screen_levels.get('blue', 0)}/Y{screen_levels.get('yellow', 0)}"
    )
  else:
    warning("Insight Tree opened but goddess status row was not readable.")

  _close_insight_tree()
  sleep(0.4)
  return gm_run_state.goddess_levels()


def _click_absorb_on_tree():
  """Click the green Absorb button on the Insight Tree screen (not the confirm popup)."""
  path = GM_TEMPLATES["insight_tree_absorb_btn_active"]
  if _asset_exists(path) and device_action.locate_and_click(path, min_search_time=get_secs(2)):
    return True
  return False


def _confirm_absorb_popup():
  """
  After tree Absorb, Global EN shows a Confirmation popup with Close | Absorb.
  Must click Absorb here — closing cancels the absorb.
  """
  absorb_paths = (
    GM_TEMPLATES["burst_confirm_btn"],
    GM_TEMPLATES["insight_tree_absorb_btn_active"],
  )
  close_paths = (
    GM_TEMPLATES["wisdom_acquired_popup_close_btn"],
    "assets/buttons/close_btn.png",
  )
  for _ in range(12):
    device_action.flush_screenshot_cache()
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
    # Gate on Close so we don't re-click the tree Absorb before the popup appears.
    has_close = any(
      _asset_exists(path) and _match_found(_safe_match(path, screenshot, 0.75))
      for path in close_paths
    )
    if not has_close:
      sleep(0.35)
      continue
    for path in absorb_paths:
      if not _asset_exists(path):
        continue
      match = _safe_match(path, screenshot, 0.75)
      if _match_found(match):
        x, y, w, h = match[0]
        cx = x + constants.GAME_WINDOW_BBOX[0] + w // 2
        cy = y + constants.GAME_WINDOW_BBOX[1] + h // 2
        info("Absorb confirmation popup — clicking Absorb.")
        device_action.click(target=(cx, cy))
        sleep(0.5)
        return True
    sleep(0.35)
  return False


def _close_insight_tree():
  if _asset_exists(GM_TEMPLATES["insight_tree_close_btn"]):
    device_action.locate_and_click(GM_TEMPLATES["insight_tree_close_btn"], min_search_time=get_secs(3))
    sleep(0.5)
    return True
  # Generic close as fallback.
  device_action.locate_and_click("assets/buttons/close_btn.png", min_search_time=get_secs(1))
  sleep(0.5)
  return True


def activate_wisdom(options=None):
  """
  Global EN absorb flow:
  1) Open Insight Tree via Wisdom Ready lobby button or Wisdom Acquired Confirm
  2) Click Absorb on the tree
  3) Confirm Absorb on the Confirmation popup (Close would cancel)
  4) Wait through goddess animation (returns to tree with level up)
  5) Close the Insight Tree
  """
  info("Activating Grand Masters Divine Wisdom.")
  if not _open_insight_tree_for_absorb():
    warning("Could not open Insight Tree for absorb.")
    return False

  if not _click_absorb_on_tree():
    warning("Absorb button not found on Insight Tree.")
    _close_insight_tree()
    return False

  if not _confirm_absorb_popup():
    warning("Absorb confirmation popup not confirmed — refusing to Close (would cancel).")
    # Still try once more with locate_and_click in case match threshold was tight.
    confirmed = False
    for path in (GM_TEMPLATES["burst_confirm_btn"], GM_TEMPLATES["insight_tree_absorb_btn_active"]):
      if _asset_exists(path) and device_action.locate_and_click(path, min_search_time=get_secs(2)):
        confirmed = True
        break
    if not confirmed:
      warning("Leaving Confirmation popup open for manual Absorb.")
      return False

  # Goddess animation plays, then UI returns to the Insight Tree with updated Lvl.
  sleep(2.5)
  screenshot = None
  for _ in range(15):
    device_action.flush_screenshot_cache()
    screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
    # Absorb succeeded when active absorb is gone / inactive absorb or close is visible.
    if _match_found(_safe_match(GM_TEMPLATES["insight_tree_close_btn"], screenshot, 0.75)):
      if not _match_found(_safe_match(GM_TEMPLATES["insight_tree_absorb_btn_active"], screenshot, 0.8)):
        break
    if _match_found(_safe_match(GM_TEMPLATES["insight_tree_absorb_btn_inactive"], screenshot, 0.75)):
      break
    # Still animating / connecting.
    sleep(0.4)

  # Sync goddess levels from the tree before closing.
  # Prefer template/OCR reads, but never invent levels for goddesses we didn't just raise.
  device_action.flush_screenshot_cache()
  screenshot = device_action.screenshot(region_ltrb=constants.GAME_WINDOW_BBOX)
  pending_color = None
  try:
    pending_color = (options or {}).get("gm_pending_color")
  except Exception:
    pending_color = None
  screen_levels = None
  if _tree_goddess_ui_visible(screenshot):
    screen_levels = read_goddess_levels(screenshot, allow_tracked_fallback=False)
    tracked = gm_run_state.goddess_levels()
    reconciled = dict(tracked)
    for color in ("red", "blue", "yellow"):
      value = screen_levels.get(color)
      if value is None:
        continue
      # Allow screen to set Unobtained/explicit Lvl; block noisy upward spikes on other colors.
      if value <= tracked.get(color, 0):
        reconciled[color] = value
      elif pending_color and color == pending_color:
        reconciled[color] = value
      elif value == tracked.get(color, 0) + 1 and not pending_color:
        reconciled[color] = value
      else:
        debug(
          f"Ignoring suspicious level for {color}: screen={value} tracked={tracked.get(color, 0)} "
          f"pending={pending_color}"
        )
    # If the absorbed color didn't parse, bump it by one from tracked.
    if pending_color in reconciled and screen_levels.get(pending_color) is None:
      reconciled[pending_color] = tracked.get(pending_color, 0) + 1
    screen_levels = reconciled
    gm_run_state.sync_goddess_levels(screen_levels)
    gm_run_state.levels_synced_from_tree = True
    info(
      f"Goddess levels after absorb: "
      f"R{screen_levels.get('red', 0)}/B{screen_levels.get('blue', 0)}/Y{screen_levels.get('yellow', 0)}"
    )

  _close_insight_tree()
  sleep(0.5)
  return screen_levels if screen_levels is not None else True


def grandmasters_race_function():
  """Handle year-end GM race / finals click-through (not normal career goal races)."""
  from core.actions import start_race

  info("Grand Masters race flow started.")
  # Already on paddock (View Results / Race) from a previous partial run?
  if device_action.locate("assets/buttons/view_results.png", min_search_time=get_secs(0.5), region_ltrb=constants.SCREEN_BOTTOM_BBOX) or \
     device_action.locate("assets/buttons/race_btn.png", min_search_time=get_secs(0.5), region_ltrb=constants.SCREEN_BOTTOM_BBOX):
    # Prefer full start_race if view_results is up; otherwise continue race buttons.
    if device_action.locate("assets/buttons/view_results.png", min_search_time=get_secs(0.3), region_ltrb=constants.SCREEN_BOTTOM_BBOX):
      info("GM race: paddock screen detected — continuing with normal race pipeline.")
      start_race()
      return True

  gm_race_keys = ("gm_finals_race_btn", "gm_race_grow_up", "gm_race_wbc", "gm_race_swbc")
  tries = 0
  while tries < 25:
    device_action.flush_screenshot_cache()
    screenshot = device_action.screenshot()
    for key in gm_race_keys:
      path = GM_TEMPLATES[key]
      match = _safe_match(path, screenshot, 0.75)
      if _match_found(match):
        x, y, w, h = match[0]
        cx = x + constants.GAME_WINDOW_BBOX[0] + w // 2
        cy = y + constants.GAME_WINDOW_BBOX[1] + h // 2
        device_action.click(target=(cx, cy))
        sleep(1)
        _gm_race_start()
        return True
    if device_action.locate_and_click("assets/buttons/next_btn.png", min_search_time=get_secs(0.3)):
      sleep(0.5)
    tries += 1
    sleep(0.4)
  warning("Grand Masters race buttons not found.")
  return False


def _gm_race_start():
  """
  After clicking a GM year-end race banner (SWBC/WBC/Grow-up/finals), reuse the
  normal career race pipeline: Race buttons → paddock (View Results / Race) →
  Race! → skip → post-race closes.
  The old stripped flow clicked Race once then waited for Next and stalled on
  the paddock screen.
  """
  from core.actions import click_race_buttons, start_race

  sleep(1)
  # Optional energy / consecutive-race OK prompt.
  device_action.locate_and_click("assets/buttons/ok_btn.png", min_search_time=get_secs(1))
  sleep(0.3)
  click_race_buttons()
  sleep(0.5)
  start_race()
  # Extra GM result / next screens if the shared pipeline left one up.
  sleep(0.5)
  if _asset_exists(GM_TEMPLATES["gm_race_result_next"]):
    device_action.locate_and_click(GM_TEMPLATES["gm_race_result_next"], min_search_time=get_secs(3))
  device_action.locate_and_click("assets/buttons/next_btn.png", min_search_time=get_secs(2), region_ltrb=constants.SCREEN_BOTTOM_BBOX)
  device_action.locate_and_click("assets/buttons/close_btn.png", min_search_time=get_secs(2))


def handle_gm_lobby_popups():
  """Click through GM-specific mid-screen banners / year-end race prompts. Returns True if handled."""
  screenshot = device_action.screenshot()

  # Wisdom Acquired popup: dismiss with Close so lobby shows Wisdom Ready button.
  # Absorb is decided later by policy via activate_wisdom() (opens tree then Absorb).
  if _match_found(_safe_match(GM_TEMPLATES["wisdom_acquired_popup_name"], screenshot, 0.75)):
    info("Wisdom Acquired popup detected — closing to lobby (absorb this turn).")
    gm_run_state.mark_wisdom_acquired()
    if device_action.locate_and_click(
      GM_TEMPLATES["wisdom_acquired_popup_close_btn"], min_search_time=get_secs(1)
    ):
      sleep(0.5)
      return True
    # Fallback confirm then immediately close tree if Confirm was the only option.
    if device_action.locate_and_click(
      GM_TEMPLATES["wisdom_acquired_popup_confirm_btn"], min_search_time=get_secs(1)
    ):
      sleep(0.5)
      _close_insight_tree()
      return True

  # Only distinctive GM year-end / finals banners — never generic Race Day / "Race!".
  for key in ("gm_finals_race_btn", "gm_race_grow_up", "gm_race_wbc", "gm_race_swbc"):
    path = GM_TEMPLATES[key]
    if _match_found(_safe_match(path, screenshot, 0.8)):
      grandmasters_race_function()
      return True
  if device_action.locate_and_click("assets/buttons/close_btn.png", min_search_time=get_secs(0.3)):
    return True
  return False


def pick_ancestors_fragment_color(target_color):
  """
  Click the Ancestors post-training color choice.
  Options are top→bottom: red, blue, yellow.
  """
  order = {"red": 0, "blue": 1, "yellow": 2}
  idx = order.get(target_color, 1)
  # Event choice buttons share the same layout as other multi-choice events.
  choice_templates = [
    "assets/icons/event_choice_1.png",
    "assets/icons/event_choice_2.png",
    "assets/icons/event_choice_3.png",
  ]
  # Prefer matching by index via locate of choice icons sorted by Y.
  screenshot = device_action.screenshot()
  matches = device_action.match_template(choice_templates[0], screenshot) if _asset_exists(choice_templates[0]) else []
  # Fallback: try each choice template
  if not matches:
    for path in choice_templates:
      if device_action.locate_and_click(path, min_search_time=get_secs(0.5)):
        return True
    return False
  matches = sorted(matches, key=lambda m: m[1])
  if idx >= len(matches):
    idx = len(matches) - 1
  x, y, w, h = matches[idx]
  cx = x + constants.GAME_WINDOW_BBOX[0] + w // 2
  cy = y + constants.GAME_WINDOW_BBOX[1] + h // 2
  device_action.click(target=(cx, cy))
  return True
