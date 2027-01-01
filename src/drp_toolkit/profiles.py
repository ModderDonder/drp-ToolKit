"""Format selection profiles shared by clients."""

import json
from pathlib import Path


def read_profile(path: Path) -> dict:
    """Read format selection options; paths retain CLI resolution rules."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) - {"disable", "add", "only"}:
        raise ValueError("Profile must be an object with disable, add, only keys")
    for key, value in data.items():
        if not isinstance(value, list) or not all(
            isinstance(item, str) and item for item in value
        ):
            raise ValueError(f"Profile {key} must be a list of nonempty strings")
    return data



def save_profile(path: Path, selection: dict) -> None:
    """Create a new profile without overwriting an existing file."""
    with path.open("x", encoding="utf-8") as f:
        json.dump({k: v for k, v in selection.items() if v is not None}, f,
                  ensure_ascii=False, indent=2)
        f.write("\n")
