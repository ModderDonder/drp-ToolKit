
from pathlib import Path

import pytest

from drp_toolkit.detection import (
    FormatDetector,
    FormatDefinitionError,
    load_formats,
)


@pytest.fixture
def detector():
    path = Path(__file__).resolve().parents[1] / "formats" / "default.json"
    return FormatDetector(load_formats(path))


def test_detect_ntp3(detector):
    result = detector.detect(b"NTP3" + b"\x00" * 20)
    assert result.is_known
    assert result.extension == ".nut"


def test_detect_nus3bank(detector):
    data = b"NUS3" + b"\x00" * 4 + b"BANK"
    result = detector.detect(data)
    assert result.extension == ".nus3bank"


def test_detect_nus3conf(detector):
    data = b"NUS3" + b"\x00" * 4 + b"CNF "
    result = detector.detect(data)
    assert result.extension == ".nus3conf"


def test_incomplete_signature(detector):
    result = detector.detect(b"NUS3")
    assert not result.is_known
    assert result.extension == ".bin"


def test_unknown_and_empty(detector):
    for data in (b"", b"unknown data"):
        result = detector.detect(data)
        assert not result.is_known
        assert result.extension == ".bin"


def test_description_fallback(detector):
    result = detector.detect(b"NTP3")
    definition = result.definition
    assert definition is not None
    assert definition.get_description("ja")
    assert definition.get_description("missing") == (
        definition.get_description("en")
    )


def test_invalid_json(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(FormatDefinitionError):
        load_formats(path)


def test_invalid_signature(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text(
        '{"version":1,"formats":[{"name":"test",'
        '"extension":".test","signatures":'
        '[{"offset":0,"bytes":"ZZ"}]}]}',
        encoding="utf-8",
    )
    with pytest.raises(FormatDefinitionError):
        load_formats(path)
