
"""Build and serialize DRP Subfiles."""

from drp_toolkit.compression import compress_data
from drp_toolkit.exceptions import DRPFormatError
from drp_toolkit.structures import DRPSubfile


SIZE_FIELD_LENGTH = 4
SUBFILE_ALIGNMENT = 0x10
MAX_DECOMPRESSED_SIZE = 0xFFFFFFFF


def build_subfile(
    data: bytes,
    level: int = 9,
    padding_byte: bytes = b"\x00",
) -> DRPSubfile:
    """Create a DRP Subfile from decompressed data."""

    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")

    if len(data) > MAX_DECOMPRESSED_SIZE:
        raise DRPFormatError(
            "Decompressed data is too large for the 4-byte size field."
        )

    if not isinstance(padding_byte, bytes):
        raise TypeError("padding_byte must be bytes")

    if len(padding_byte) != 1:
        raise ValueError("padding_byte must contain exactly one byte")

    compressed_data = compress_data(data, level=level, verify=True)

    size_field = len(data).to_bytes(4, "big")
    content = size_field + compressed_data

    padding_size = (
        -len(content)
    ) % SUBFILE_ALIGNMENT

    padding = padding_byte * padding_size
    raw_data = content + padding

    return DRPSubfile(
        decompressed_size=len(data),
        compressed_data=compressed_data,
        padding=padding,
        raw_data=raw_data,
    )


def serialize_subfile(subfile: DRPSubfile) -> bytes:
    """Serialize an existing DRPSubfile into its stored byte format."""

    if not isinstance(subfile, DRPSubfile):
        raise TypeError("subfile must be a DRPSubfile")

    if not 0 <= subfile.decompressed_size <= MAX_DECOMPRESSED_SIZE:
        raise DRPFormatError("Invalid decompressed size.")

    if not isinstance(subfile.compressed_data, bytes):
        raise TypeError("compressed_data must be bytes")

    if not isinstance(subfile.padding, bytes):
        raise TypeError("padding must be bytes")

    size_field = subfile.decompressed_size.to_bytes(4, "big")
    raw_data = size_field + subfile.compressed_data + subfile.padding

    if len(raw_data) % SUBFILE_ALIGNMENT != 0:
        raise DRPFormatError(
            "Serialized Subfile size is not 16-byte aligned."
        )

    return raw_data
