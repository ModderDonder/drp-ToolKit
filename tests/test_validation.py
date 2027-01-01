
import zlib

from drp_toolkit.structures import DRPHeader, DRPEntry, DRPSubfile
from drp_toolkit.validation import validate_archive


def make_test_archive():
    original = b"DRP validation test data"
    compressed = zlib.compress(original)

    padding_size = (-(4 + len(compressed))) % 0x10
    padding = b"\x00" * padding_size
    end_offset = 4 + len(compressed) + len(padding)

    subfile = DRPSubfile(
        decompressed_size=len(original),
        compressed_data=compressed,
        padding=padding,
        raw_data=b"",
    )

    entry = DRPEntry(
        name_raw=b"test_entry\x00",
        filetype_a=0x1000,
        filetype_b=0x000D,
        entry_size=0x60 + end_offset,
        unknown_48=0,
        subfile_count=1,
        padding_field=0,
        file_end_offsets=(end_offset, 0, 0, 0),
        subfiles=[subfile],
        raw_header=b"\x00" * 0x60,
    )

    header = DRPHeader(
        raw=b"\x00" * 0x60,
        unknown_14=2,
        entry_count=1,
        randxs_seed=0,
    )

    return header, [entry]


def test_valid_archive():
    header, entries = make_test_archive()

    report = validate_archive(header, entries)

    assert report.is_valid
    assert len(report.errors) == 0
    assert report.warnings == []


def test_entry_count_mismatch():
    header, entries = make_test_archive()
    header.entry_count = 2

    report = validate_archive(header, entries)

    assert not report.is_valid
    assert any(
        issue.code == "ENTRY_COUNT_MISMATCH"
        for issue in report.errors
    )


def test_subfile_count_mismatch():
    header, entries = make_test_archive()
    entries[0].subfile_count = 2

    report = validate_archive(header, entries)

    assert not report.is_valid
    assert any(
        issue.code == "SUBFILE_COUNT_MISMATCH"
        for issue in report.errors
    )


def test_invalid_zlib_stream():
    header, entries = make_test_archive()
    entries[0].subfiles[0].compressed_data = b"invalid"

    report = validate_archive(header, entries)

    assert not report.is_valid
    assert any(
        issue.code == "INVALID_ZLIB_STREAM"
        for issue in report.errors
    )

def test_subfile_count_too_large_does_not_crash():
    header, entries = make_test_archive()
    entries[0].subfile_count = 5

    report = validate_archive(header, entries)

    assert not report.is_valid
    assert any(
        issue.code == "INVALID_SUBFILE_COUNT"
        for issue in report.errors
    )


def test_invalid_offset_table():
    header, entries = make_test_archive()
    entries[0].file_end_offsets = (0x20, 0)

    report = validate_archive(header, entries)

    assert not report.is_valid
    assert any(
        issue.code == "INVALID_OFFSET_TABLE"
        for issue in report.errors
    )


def test_entry_size_mismatch():
    header, entries = make_test_archive()
    entries[0].entry_size += 0x10

    report = validate_archive(header, entries)

    assert not report.is_valid
    assert any(
        issue.code == "ENTRY_SIZE_MISMATCH"
        for issue in report.errors
    )


def test_invalid_subfile_offset_order():
    header, entries = make_test_archive()
    entries[0].file_end_offsets = (0, 0, 0, 0)

    report = validate_archive(header, entries)

    assert not report.is_valid
    assert any(
        issue.code == "INVALID_SUBFILE_OFFSET"
        for issue in report.errors
    )
