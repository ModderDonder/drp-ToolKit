
import pytest

from drp_toolkit.compression import (
    compress_data,
    decompress_data,
    get_compressed_size,
    verify_compression,
)


def test_compress_and_decompress():
    original = b"DRP Toolkit compression test" * 100

    compressed = compress_data(original)

    assert decompress_data(compressed) == original


def test_compression_verification():
    original = b"DRP Toolkit"

    compressed = compress_data(original)

    assert verify_compression(original, compressed)


def test_compression_verification_invalid():
    original = b"DRP Toolkit"

    assert not verify_compression(original, b"invalid")


def test_compressed_size():
    original = b"DRP Toolkit" * 100

    compressed = compress_data(original)

    assert get_compressed_size(original) == len(compressed)


def test_invalid_compression_level():
    with pytest.raises(ValueError):
        compress_data(b"test", level=10)


def test_invalid_data_type():
    with pytest.raises(TypeError):
        compress_data("not bytes")


def test_empty_data():
    original = b""

    compressed = compress_data(original)

    assert decompress_data(compressed) == original
