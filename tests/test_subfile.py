
import zlib

import pytest

from drp_toolkit.exceptions import DRPFormatError
from drp_toolkit.subfile import build_subfile, serialize_subfile


def test_build_subfile():
    original = b"DRP Subfile reconstruction test"

    subfile = build_subfile(original)

    assert subfile.decompressed_size == len(original)
    assert zlib.decompress(subfile.compressed_data) == original


def test_build_subfile_alignment():
    original = b"Alignment test data"

    subfile = build_subfile(original)
    raw_data = serialize_subfile(subfile)

    assert len(raw_data) % 0x10 == 0
    assert len(raw_data) == len(subfile.raw_data)


def test_build_subfile_size_field():
    original = b"Size field test"

    subfile = build_subfile(original)
    raw_data = serialize_subfile(subfile)

    stored_size = int.from_bytes(raw_data[:4], "big")

    assert stored_size == len(original)


def test_build_empty_subfile():
    subfile = build_subfile(b"")

    assert subfile.decompressed_size == 0
    assert zlib.decompress(subfile.compressed_data) == b""
    assert len(serialize_subfile(subfile)) % 0x10 == 0


def test_invalid_padding_byte():
    with pytest.raises(ValueError):
        build_subfile(b"test", padding_byte=b"XX")


def test_serialize_rejects_unaligned_subfile():
    subfile = build_subfile(b"test")
    subfile.padding = b""

    with pytest.raises(DRPFormatError):
        serialize_subfile(subfile)
def test_serialize_rejects_unaligned_subfile():
    subfile = build_subfile(b"test")
    subfile.padding += b"\x00"

    with pytest.raises(DRPFormatError):
        serialize_subfile(subfile)