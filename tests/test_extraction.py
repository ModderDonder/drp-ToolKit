
import zlib

import pytest

from drp_toolkit.structures import DRPSubfile, DRPEntry
from drp_toolkit.extraction import (
    decompress_subfile,
    extract_subfile,
    extract_entry,
)


def make_subfile(data: bytes) -> DRPSubfile:
    return DRPSubfile(
        decompressed_size=len(data),
        compressed_data=zlib.compress(data),
    )


def make_entry(name: str, subfiles: list) -> DRPEntry:
    return DRPEntry(
        name_raw=name.encode("ascii").ljust(0x40, b"\x00"),
        filetype_a=0x1000,
        filetype_b=0x000D,
        entry_size=0x60,
        unknown_48=0,
        subfile_count=len(subfiles),
        padding_field=0,
        file_end_offsets=(0, 0, 0, 0),
        subfiles=subfiles,
        raw_header=b"",
    )


def test_decompress_subfile():
    original = b"DRP extraction test"

    subfile = make_subfile(original)

    assert decompress_subfile(subfile) == original


def test_extract_subfile(tmp_path):
    original = b"Subfile data"

    subfile = make_subfile(original)
    output = tmp_path / "test.bin"

    result = extract_subfile(subfile, output)

    assert result.read_bytes() == original


def test_extract_subfile_no_overwrite(tmp_path):
    subfile = make_subfile(b"new data")
    output = tmp_path / "test.bin"

    output.write_bytes(b"old data")

    with pytest.raises(FileExistsError):
        extract_subfile(subfile, output)

    assert output.read_bytes() == b"old data"


def test_extract_entry(tmp_path):
    entry = make_entry(
        "test_entry",
        [
            make_subfile(b"first"),
            make_subfile(b"second"),
        ],
    )

    files = extract_entry(entry, tmp_path, entry_index=0)

    assert len(files) == 2
    assert files[0].read_bytes() == b"first"
    assert files[1].read_bytes() == b"second"


def test_decompress_invalid_data():
    subfile = DRPSubfile(
        decompressed_size=10,
        compressed_data=b"invalid",
    )

    from drp_toolkit.exceptions import DRPFormatError

    with pytest.raises(DRPFormatError):
        decompress_subfile(subfile)
