# Grand Masters UI Capture Checklist

Capture crops at the bot's window scale (same resolution as existing `assets/unity/` templates).
Place files in this folder unless noted otherwise.

Global EN notes (from live capture):
- When the tree fills, a **"Wisdom Acquired!"** popup appears (Confirm opens tree, Close returns to lobby).
- Lobby does **not** show a colored absorb button; the Insight Tree button gains a **"Wisdom Ready"** label.
- Absorb is the green **Absorb** button on the Insight Tree; a **Confirmation** popup follows (Close | Absorb) — must click Absorb again; then goddess animation, then the tree with a level up.

## Scenario detection
- [x] `assets/scenario_banner/grandmasters.png` — banner from career Details screen

## Wisdom / Divine Wisdom (Global EN flow)
- [x] `insight_tree_btn.png` — normal Insight Tree lobby button
- [x] `insight_tree_whisdom_ready_btn.png` — lobby button with "Wisdom Ready" label
- [x] `whisdom_acquired_popup_name.png` — "Wisdom Acquired!" title
- [x] `whisdom_acquired_popup_confirm_btn.png`
- [x] `whisdom_acquired_popup_close_btn.png`
- [x] `insight_tree_absorb_btn_active.png` — green Absorb on the tree
- [x] `insight_tree_absorb_btn_inactive.png`
- [x] `insight_tree_close_btn.png`
- [x] `burst_confirm_btn.png` — green Absorb on the Confirmation popup after tree Absorb
- [x] `burst_active_red.png` / `burst_active_blue.png` / `burst_active_yellow.png`
- [x] `training_lv6_badge.png` (red burst facility border)
- [x] `full_insight_tree_open.png` — full dump for slot/pip calibration

## Fragment table
- [x] `table_slot_empty.png`
- [x] `frag_type_*.png` — reference crops only (policy ignores training type; color via HSV)
- [x] `frag_x2_badge.png` — facility preview double-fragment badge
- [x] Recalibrated `GM_FRAGMENT_TABLE_SLOT_POINTS` from `lobby_tree-half-full.png`
- [x] Fragment color via HSV ring samples (`_classify_fragment_color`); RGB refs kept as fallback

## Goddess levels
- [x] `goddess_red_portrait.png` / `goddess_blue_portrait.png` / `goddess_yellow_portrait.png`
- [x] `goddess_lv_pip_lit.png` (= "Lvl 1" text) / `goddess_lv_pip_unlit.png` (= "Unobtained")
- [x] `full_insight_tree_open_blue_lit.png` — status regions (L→R yellow/red/blue)
- [x] `full_insight_tree_open_levels_Y4R3B2.png` — multi-level OCR check (do not use Lvl1 template; it matches Lvl2+)
- [x] `full_insight_tree_open_levels_Y5R3B2.png` — Lvl 5 + gold MAX under yellow
- Levels: portrait-anchored OCR of Unobtained/Lvl N/MAX; lobby uses tracked counts between opens

## Ancestors (Progenitors and Guides)
- [x] `ancestors_icon.png`
- [x] `ancestors_passion_icon.png`
- [x] `ancestors_date_btn.png` / `ancestors_event.png`
- [x] `ancestors_fragment_choice_event.png`
- [x] `ancestors_date4_choice_event.png`

## Races
- [ ] ~~`gm_race_btn.png`~~ — unused (same as normal career Race Day / "Race!"; caused false GM race flow)
- [x] `gm_race_grow_up.png` / `gm_race_wbc.png` / `gm_race_swbc.png` — year-end GM races only
- [x] `gm_finals_race_btn.png` / `gm_finale_timer.png`
- [x] `gm_race_result_next.png`

## End of run
- [x] `gm_skill_goddess_choice.png`

## Region calibration (full-screen dumps)
Use `python -m devtools.gm_capture` during a live run, or drop full lobby/training screenshots into `devtools/gm_captures/`.
Needed to tune: energy, turn, year, criteria, failure, stat gains, support icons, fragment strip, option fragment offsets.
- [x] `lobby_dump.png` present in this folder
- [x] Facility jewels: HSV scan of region above each training button (`GM_OPTION_FRAGMENT_SEARCH`)
- [x] Mid-career relaunch: `logs/gm_run_state.json` (levels, dates, passion, finale turn)
- [x] Finale clock: GM Underway turn digit = turns remaining (5 → training turn 1)
- [x] Burst: `burst_active_*.png` + `training_lv6_badge.png`
- [x] End-run skill pick order: Darley (red), Byerley (yellow), Godolphin (blue)
