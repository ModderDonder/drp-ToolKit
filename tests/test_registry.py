"""Tests for the format registry."""

import json

import pytest

from drp_toolkit.detection.loader import FormatDefinitionError
from drp_toolkit.detection.registry import FormatRegistry


def write_formats(path, name):
    data = {
        "version": 1,
        "formats": [
            {
                "name": name,
                "extension": ".bin",
                "signatures": [
                    {"offset": 0, "bytes": "54 45 53 54"}
                ],
            }
        ],
    }

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )


@pytest.fixture
def formats_dir(tmp_path):
    directory = tmp_path / "formats"
    directory.mkdir()

    write_formats(directory / "default.json", "Default")
    write_formats(directory / "custom.json", "Custom")

    return directory


def test_load_all_formats(formats_dir):
    registry = FormatRegistry(formats_dir)
    definitions = registry.load()

    assert [item.name for item in definitions] == [
        "Custom",
        "Default",
    ]


def test_disable_format(formats_dir):
    registry = FormatRegistry(formats_dir)
    definitions = registry.load(disable=["custom.json"])

    assert [item.name for item in definitions] == ["Default"]


def test_add_external_format(formats_dir, tmp_path):
    external = tmp_path / "external.json"
    write_formats(external, "External")

    registry = FormatRegistry(formats_dir)
    definitions = registry.load(add=[external])

    assert [item.name for item in definitions] == [
        "Custom",
        "Default",
        "External",
    ]


def test_only_selected_format(formats_dir):
    registry = FormatRegistry(formats_dir)
    definitions = registry.load(only=["custom.json"])

    assert [item.name for item in definitions] == ["Custom"]


def test_only_external_without_default_directory(tmp_path):
    external = tmp_path / "external.json"
    write_formats(external, "External")

    registry = FormatRegistry(tmp_path / "missing")
    definitions = registry.load(only=[external])

    assert [item.name for item in definitions] == ["External"]


def test_missing_file(formats_dir):
    registry = FormatRegistry(formats_dir)

    with pytest.raises(FormatDefinitionError, match="not found"):
        registry.load(only=["missing.json"])


def test_duplicate_file(formats_dir):
    registry = FormatRegistry(formats_dir)

    with pytest.raises(FormatDefinitionError, match="Duplicate"):
        registry.load(add=["default.json"])


def test_duplicate_format_name(formats_dir):
    write_formats(formats_dir / "duplicate.json", "Default")
    registry = FormatRegistry(formats_dir)

    with pytest.raises(
        FormatDefinitionError,
        match="Duplicate format name",
    ):
        registry.load()


def test_only_and_disable_conflict(formats_dir):
    registry = FormatRegistry(formats_dir)

    with pytest.raises(FormatDefinitionError, match="combined"):
        registry.load(
            only=["default.json"],
            disable=["custom.json"],
        )


def test_only_and_add_conflict(formats_dir):
    registry = FormatRegistry(formats_dir)

    with pytest.raises(FormatDefinitionError, match="combined"):
        registry.load(
            only=["default.json"],
            add=["custom.json"],
        )


def test_empty_only(formats_dir):
    registry = FormatRegistry(formats_dir)

    with pytest.raises(FormatDefinitionError, match="at least one"):
        registry.load(only=[])


def test_invalid_json(formats_dir):
    path = formats_dir / "broken.json"
    path.write_text("{invalid", encoding="utf-8")

    registry = FormatRegistry(formats_dir)

    with pytest.raises(FormatDefinitionError, match="broken.json"):
        registry.load()