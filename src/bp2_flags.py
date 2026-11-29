"""Resolve only BlinkPuzz release flags. Explicit repository variables always win."""
import json
import os
from pathlib import Path

CONFIG = Path("config/blinkpuzz-phase2/operation.json")
KEYS = {
    "pilot": ("BLINKPUZZ_PHASE2_PILOT_ENABLED", "false", {"true", "false"}),
    "generate": ("BLINKPUZZ_PHASE2_AUTOGENERATE", "false", {"true", "false"}),
    "daily": ("BLINKPUZZ_DAILY_POST_COUNT", "2", {"2", "4"}),
}


def operation(environ=None, config=CONFIG):
    environ = os.environ if environ is None else environ
    declared = json.loads(config.read_text()) if config.exists() else {}
    if set(declared) - {key for key, _, _ in KEYS.values()}:
        raise ValueError("Unknown BlinkPuzz operating flag")
    result = {}
    for name, (key, default, allowed) in KEYS.items():
        value = str(environ.get(key) or declared.get(key, default)).lower()
        if value not in allowed:
            raise ValueError(f"Invalid {key}")
        result[name] = value
    if result["pilot"] == "true" and result["daily"] != "4":
        raise ValueError("An active BlinkPuzz trial requires the four-slot limit")
    return result


if __name__ == "__main__":
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        for name, value in operation().items():
            print(f"{name}={value}", file=f)
            print(f"BlinkPuzz {name}={value}")
