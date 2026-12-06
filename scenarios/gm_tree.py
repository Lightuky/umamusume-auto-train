"""Pure Insight Tree color projection for Grand Masters."""

from __future__ import annotations

from itertools import product

COLORS = ("red", "blue", "yellow")


def _slot_color(slot):
  if not slot:
    return None
  if isinstance(slot, dict):
    if not slot.get("filled"):
      return None
    return slot.get("color")
  return slot


def filled_colors(table):
  """Return list of 8 colors (None for empty)."""
  colors = []
  for i in range(8):
    slot = table[i] if i < len(table) else None
    colors.append(_slot_color(slot))
  while len(colors) < 8:
    colors.append(None)
  return colors[:8]


def fragment_count(table):
  return sum(1 for c in filled_colors(table) if c)


def projected_burst_color(table):
  """
  Project Divine Wisdom color from the bottom-row fragments.

  Rules (GameTora / guides):
  - Merged left crystal color = slot 1 color
  - Merged right crystal color = slot 5 color
  - If both match, that color wins
  - Else the color with more fragments among the two candidates wins
  - Tie -> unknown (50/50)
  """
  colors = filled_colors(table)
  left = colors[0]
  right = colors[4]
  if left is None and right is None:
    return "unknown"
  if left is None:
    return right
  if right is None:
    return left
  if left == right:
    return left

  counts = {left: 0, right: 0}
  for c in colors:
    if c in counts:
      counts[c] += 1
  if counts[left] > counts[right]:
    return left
  if counts[right] > counts[left]:
    return right
  return "unknown"


def slot_weight(slot_index_1based):
  """Relative importance of each bottom-row slot for color control."""
  weights = {
    1: 1.0,
    2: 0.15,
    3: 0.45,
    4: 0.15,
    5: 0.85,
    6: 0.15,
    7: 0.45,
    8: 0.15,
  }
  return weights.get(slot_index_1based, 0.1)


def _enumerate_completions(colors, fill_color=None):
  """Yield completed 8-color tables for remaining empty slots."""
  empties = [i for i, c in enumerate(colors) if c is None]
  if not empties:
    yield colors
    return
  options = (fill_color,) if fill_color else COLORS
  for combo in product(options, repeat=len(empties)):
    filled = list(colors)
    for idx, color in zip(empties, combo):
      filled[idx] = color
    yield filled


def target_probability(table, target_color, remaining_assumed=None):
  """
  Probability that the finished tree yields `target_color`.

  If remaining_assumed is a single color, empties are filled with that color only
  (useful for "what if next fragment is X"). Otherwise empties are enumerated
  over all three colors equally.
  """
  if target_color not in COLORS:
    return 0.0
  colors = filled_colors(table)
  empties = [i for i, c in enumerate(colors) if c is None]
  if not empties:
    return 1.0 if projected_burst_color(colors) == target_color else 0.0

  hits = 0
  total = 0
  for completed in _enumerate_completions(colors, fill_color=remaining_assumed):
    total += 1
    result = projected_burst_color(completed)
    if result == target_color:
      hits += 1
    elif result == "unknown":
      # Tie between slot1 and slot5 colors: half credit if target is one of them.
      left, right = completed[0], completed[4]
      if target_color in (left, right):
        hits += 0.5
  return hits / total if total else 0.0


def probability_delta_for_fragment(table, fragment_color, target_color):
  """ΔP(target) after placing fragment_color into the next empty slot."""
  colors = filled_colors(table)
  before = target_probability(colors, target_color)
  try:
    next_idx = colors.index(None)
  except ValueError:
    return 0.0
  after_table = list(colors)
  after_table[next_idx] = fragment_color
  after = target_probability(after_table, target_color)
  return after - before


def critical_slot_index(table):
  """1-based next empty slot, or None if full."""
  colors = filled_colors(table)
  for i, c in enumerate(colors):
    if c is None:
      return i + 1
  return None
