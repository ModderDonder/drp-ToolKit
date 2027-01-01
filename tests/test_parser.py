
import zlib

import pytest

from drp_toolkit.exceptions import DRPBoundsError, DRPFormatError
from drp_toolkit.parser import DRPParser


def make_test_drp(payload: bytes = b"DRP parser test"):
    compressed = zlib.compress(payload)
    subfile = (
        len(payload).to_bytes(4, "big")
        + compressed
    )
    padding_size = (-len(subfile)) % 0x10
    subfile += b"\x00" * padding_size

    entry = bytearray(0x60)
    entry[0:8] = b"test.bin"
    entry[0x44:0x48] = (0x60 + len(subfile)).to_bytes(4, "big")
    entry[0x4A:0x4C] = (1).to_bytes(2, "big")
    entry[0x50:0x54] = len(subfile).to_bytes(4, "big")
    entry_data = bytes(entry) + subfile

    header = bytearray(0x60)
    header[0x16:0x18] = (1).to_bytes(2, "big")

    return bytes(header) + entry_data, payload


def test_parse_single_subfile():
    data, expected_payload = make_test_drp()

    header, entries = DRPParser.parse(data)

    assert header.entry_count == 1
    assert len(entries) == 1

    entry = entries[0]
    assert entry.subfile_count == 1
    assert len(entry.subfiles) == 1

    subfile = entry.subfiles[0]
    assert subfile.decompressed_size == len(expected_payload)
    assert zlib.decompress(subfile.compressed_data) == expected_payload


def test_reject_short_global_header():
    with pytest.raises(DRPBoundsError):
        DRPParser.parse(b"\x00" * 10)


def test_reject_invalid_subfile_count():
    data, _ = make_test_drp()

    damaged = bytearray(data)
    damaged[0x60 + 0x4A : 0x60 + 0x4C] = (5).to_bytes(2, "big")

    with pytest.raises(DRPFormatError):
        DRPParser.parse(bytes(damaged))


def test_reject_truncated_entry():
    data, _ = make_test_drp()

    with pytest.raises(DRPBoundsError):
        DRPParser.parse(data[:-1])
