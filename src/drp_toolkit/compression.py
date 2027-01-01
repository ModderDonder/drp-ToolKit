
"""Compression utilities for DRP archives."""

import zlib

from drp_toolkit.exceptions import DRPFormatError


def compress_data(
    data: bytes,
    level: int = 9,
    verify: bool = True,
) -> bytes:
    """Compress data using Zlib.

    Args:
        data: Original data.
        level: Compression level (0-9).
        verify: Verify compressed data by decompressing it.

    Returns:
        Compressed Zlib data.
    """

    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")

    if not 0 <= level <= 9:
        raise ValueError("level must be between 0 and 9")

    try:
        compressed = zlib.compress(data, level)
    except zlib.error as exc:
        raise DRPFormatError(
            f"Zlib compression failed: {exc}"
        ) from exc

    if verify:
        try:
            decompressed = zlib.decompress(compressed)
        except zlib.error as exc:
            raise DRPFormatError(
                f"Compressed data verification failed: {exc}"
            ) from exc

        if decompressed != data:
            raise DRPFormatError(
                "Compressed data does not match original data"
            )

    return compressed


def decompress_data(data: bytes) -> bytes:
    """Decompress Zlib data."""

    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")

    try:
        return zlib.decompress(data)
    except zlib.error as exc:
        raise DRPFormatError(
            f"Zlib decompression failed: {exc}"
        ) from exc


def get_compressed_size(data: bytes, level: int = 9) -> int:
    """Return the compressed size of data."""

    return len(compress_data(data, level=level))


def verify_compression(
    original: bytes,
    compressed: bytes,
) -> bool:
    """Check whether compressed data restores the original data."""

    try:
        decompressed = decompress_data(compressed)
    except DRPFormatError:
        return False

    return decompressed == original
