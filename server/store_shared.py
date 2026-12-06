from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from update_config import SETUP_KEYS

CONFIG_DIR = Path("config")
DEFAULT_CONFIG_PATH = CONFIG_DIR / "default.json"


def load_default_config() -> dict[str, Any]:
  with open(DEFAULT_CONFIG_PATH, "r", encoding="utf-8") as default_file:
    return json.load(default_file)


def without_setup_config(config: Any) -> Any:
  if not isinstance(config, dict):
    return config
  return {key: value for key, value in config.items() if key not in SETUP_KEYS}
