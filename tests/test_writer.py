
import zlib

import pytest

from drp_toolkit.parser import DRPParser
from drp_toolkit.structures import DRPHeader, DRPEntry, DRPSubfile
from drp_toolkit.writer import rebuild_entry, rebuild_archive, write_archive


def make_test_archive():
    original = b"DRP writer test data"
    compressed = zlib.compress(original)

    padding_size = (-(4 + len(compressed))) % 0x10
    padding = b"\x00" * padding_size
    end_offset = 4 + len(compressed) + len(padding)

    subfile = DRPSubfile(
        decompressed_size=len(original),
        compressed_data=compressed,
        padding=padding,
        raw_data=(
            len(original).to_bytes(4, "big")
            + compressed
            + padding
        ),
    )

    entry_header = bytearray(0x60)
    entry_header[0:11] = b"test_entry\x00"
    entry_header[0x40:0x42] = (0x1000).to_bytes(2, "big")
    entry_header[0x42:0x44] = (0x000D).to_bytes(2, "big")
    entry_header[0x44:0x48] = (0x60 + end_offset).to_bytes(4, "big")
    entry_header[0x4A:0x4C] = (1).to_bytes(2, "big")
    entry_header[0x50:0x54] = end_offset.to_bytes(4, "big")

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
        raw_header=bytes(entry_header),
    )

    global_header = bytearray(0x60)
    global_header[0x16:0x18] = (1).to_bytes(2, "big")

    header = DRPHeader(
        raw=bytes(global_header),
        unknown_14=0,
        entry_count=1,
        randxs_seed=0,
    )

    return header, [entry], original


def test_rebuild_entry():
    header, entries, original = make_test_archive()

    rebuilt = rebuild_entry(entries[0])

    parsed_header, parsed_entries = DRPParser.parse(
        bytes(header.raw) + rebuilt
    )

    assert len(parsed_entries) == 1
    assert zlib.decompress(
        parsed_entries[0].subfiles[0].compressed_data
    ) == original


def test_rebuild_archive():
    header, entries, original = make_test_archive()

    rebuilt = rebuild_archive(header, entries)
    parsed_header, parsed_entries = DRPParser.parse(rebuilt)

    assert parsed_header.entry_count == 1
    assert len(parsed_entries) == 1
    assert zlib.decompress(
        parsed_entries[0].subfiles[0].compressed_data
    ) == original


def test_write_archive(tmp_path):
    header, entries, original = make_test_archive()
    output_path = tmp_path / "rebuilt.drp"

    result = write_archive(header, entries, output_path)

    assert result.exists()

    parsed_header, parsed_entries = DRPParser.parse(
        result.read_bytes()
    )

    assert len(parsed_entries) == 1
    assert zlib.decompress(
        parsed_entries[0].subfiles[0].compressed_data
    ) == original


def test_write_archive_no_overwrite(tmp_path):
    header, entries, _ = make_test_archive()
    output_path = tmp_path / "rebuilt.drp"
    output_path.write_bytes(b"existing")

    with pytest.raises(FileExistsError):
        write_archive(header, entries, output_path)

    assert output_path.read_bytes() == b"existing"


def test_rebuild_does_not_modify_original():
    header, entries, _ = make_test_archive()

    original_entry_header = entries[0].raw_header
    original_compressed = entries[0].subfiles[0].compressed_data

    rebuild_archive(header, entries)

    assert entries[0].raw_header == original_entry_header
    assert entries[0].subfiles[0].compressed_data == original_compressed
