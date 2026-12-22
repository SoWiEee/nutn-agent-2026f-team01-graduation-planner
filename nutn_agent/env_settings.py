"""Read one setting from the environment, or from the repository's .env file."""

from __future__ import annotations

import os
from pathlib import Path


def load_setting(name: str, default: str = "") -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value

    dotenv_path = Path(__file__).resolve().parents[1] / ".env"
    if dotenv_path.is_file():
        for raw_line in dotenv_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if line.startswith("export "):
                line = line[len("export ") :].lstrip()
            key, separator, setting = line.partition("=")
            if separator and key.strip() == name:
                setting = setting.strip()
                if len(setting) >= 2 and setting[0] == setting[-1] and setting[0] in "\"'":
                    setting = setting[1:-1]
                if setting:
                    return setting
    return default
