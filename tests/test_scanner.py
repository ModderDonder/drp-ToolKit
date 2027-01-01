"""Tests for the DRP archive scanner."""

from types import SimpleNamespace
from unittest.mock import Mock

from drp_toolkit.scanner import DRPScanner


def test_scan_empty_archive():
    archive = Mock()
    archive.entries = []

    detector = Mock()
    report = DRPScanner(detector).scan(archive)

    assert report.entry_count == 0
    assert report.subfile_count == 0
    assert report.known_count == 0
    assert report.unknown_count == 0
    assert report.format_counts == {}

    detector.detect.assert_not_called()


def test_scan_subfiles():
    archive = Mock()
    archive.entries = [
        SimpleNamespace(
            name_raw=b"example\x00",
            subfiles=[
                SimpleNamespace(compressed_data=b"abc"),
                SimpleNamespace(compressed_data=b"de"),
            ],
        ),
    ]

    archive.get_subfile_data.side_effect = [
        b"TEST" + b"\x00" * 20,
        b"unknown",
    ]

    detector = Mock()
    detector.detect.side_effect = [
        SimpleNamespace(
            name="Test Format",
            extension=".test",
            confidence="high",
            is_known=True,
        ),
        SimpleNamespace(
            name="Unknown",
            extension=".bin",
            confidence="none",
            is_known=False,
        ),
    ]

    report = DRPScanner(detector).scan(archive)

    assert report.entry_count == 1
    assert report.subfile_count == 2
    assert report.known_count == 1
    assert report.unknown_count == 1

    assert report.format_counts == {
        "Test Format": 1,
        "Unknown": 1,
    }

    first = report.subfiles[0]
    assert first.entry_index == 0
    assert first.subfile_index == 0
    assert first.entry_name == "example"
    assert first.confidence == "high"
    assert first.compressed_size == 3
    assert first.decompressed_size == 24
    assert len(first.first_bytes) == 16

    second = report.subfiles[1]
    assert second.subfile_index == 1
    assert second.first_bytes == b"unknown"
    assert second.confidence == "none"
    assert not second.is_known