
import json
from pathlib import Path

from .models import FormatDefinition, Signature


class FormatDefinitionError(ValueError):
    """Invalid format definition."""


def _require_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FormatDefinitionError(
            f"{field}: expected a non-empty string"
        )
    return value


def _parse_signature(raw: object) -> Signature:
    if not isinstance(raw, dict):
        raise FormatDefinitionError("signature must be an object")

    offset = raw.get("offset")
    if type(offset) is not int or offset < 0:
        raise FormatDefinitionError(
            "signature offset must be a non-negative integer"
        )

    hex_string = _require_string(
        raw.get("bytes"), "signature bytes"
    )

    try:
        data = bytes.fromhex(hex_string)
    except ValueError as exc:
        raise FormatDefinitionError(
            f"Invalid hexadecimal bytes: {hex_string}"
        ) from exc

    if not data:
        raise FormatDefinitionError("signature bytes cannot be empty")

    return Signature(offset=offset, data=data)


def _parse_format(raw: object) -> FormatDefinition:
    if not isinstance(raw, dict):
        raise FormatDefinitionError("format must be an object")

    name = _require_string(raw.get("name"), "name")
    extension = _require_string(raw.get("extension"), "extension")

    if not extension.startswith(".") or len(extension) < 2:
        raise FormatDefinitionError("invalid extension")

    category = _require_string(
        raw.get("category", "unknown"), "category"
    )

    signatures = raw.get("signatures")
    if not isinstance(signatures, list) or not signatures:
        raise FormatDefinitionError(
            "signatures must be a non-empty array"
        )

    confidence = raw.get("confidence", "medium")
    if confidence not in ("high", "medium", "low"):
        raise FormatDefinitionError("invalid confidence")

    priority = raw.get("priority", 100)
    if type(priority) is not int:
        raise FormatDefinitionError("priority must be an integer")

    descriptions = raw.get("descriptions", {})
    if not isinstance(descriptions, dict) or not all(
        isinstance(k, str) and isinstance(v, str)
        for k, v in descriptions.items()
    ):
        raise FormatDefinitionError("invalid descriptions")

    references = raw.get("references", [])
    if not isinstance(references, list) or not all(
        isinstance(item, str) for item in references
    ):
        raise FormatDefinitionError("invalid references")

    notes = raw.get("notes", "")
    if not isinstance(notes, str):
        raise FormatDefinitionError("notes must be a string")

    return FormatDefinition(
        name=name,
        extension=extension,
        category=category,
        signatures=tuple(
            _parse_signature(item) for item in signatures
        ),
        confidence=confidence,
        priority=priority,
        descriptions=descriptions,
        references=tuple(references),
        notes=notes,
    )


def load_formats(path: str | Path) -> tuple[FormatDefinition, ...]:
    path = Path(path)

    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise FormatDefinitionError(
            f"{path}: invalid JSON: {exc}"
        ) from exc

    if not isinstance(raw, dict):
        raise FormatDefinitionError("root must be an object")

    if type(raw.get("version")) is not int or raw["version"] != 1:
        raise FormatDefinitionError("unsupported version")

    formats = raw.get("formats")
    if not isinstance(formats, list):
        raise FormatDefinitionError("formats must be an array")

    result = []
    for index, item in enumerate(formats):
        try:
            result.append(_parse_format(item))
        except FormatDefinitionError as exc:
            raise FormatDefinitionError(
                f"{path}: formats[{index}]: {exc}"
            ) from exc

    return tuple(result)
