from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

CONFIG_DIR = Path("config")
CONFIG_PATTERN = re.compile(r"^config_(\d+)$")
_reserved_config_numbers: set[int] = set()


def _existing_config_numbers() -> list[int]:
  numbers: set[int] = set(_reserved_config_numbers)
  if CONFIG_DIR.exists():
    for file_path in CONFIG_DIR.glob("*.json"):
      if not file_path.is_file():
        continue
      match = CONFIG_PATTERN.match(file_path.stem)
      if match:
        numbers.add(int(match.group(1)))
  return sorted(numbers)


def next_config_id() -> str:
  expected = 1
  for number in _existing_config_numbers():
    if number != expected:
      break
    expected += 1
  _reserved_config_numbers.add(expected)
  return f"config_{expected}"


def save_named_config(config_id: str, config: dict[str, Any]) -> Path:
  CONFIG_DIR.mkdir(parents=True, exist_ok=True)
  output_path = CONFIG_DIR / f"{config_id}.json"
  with open(output_path, "w", encoding="utf-8") as config_file:
    json.dump(config, config_file, indent=2)
  return output_path
