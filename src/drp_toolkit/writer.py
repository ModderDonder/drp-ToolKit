"""Build DRP archive data from parsed entries."""

from pathlib import Path

from drp_toolkit.exceptions import DRPFormatError
from drp_toolkit.extraction import decompress_subfile
from drp_toolkit.structures import DRPEntry, DRPHeader
from drp_toolkit.subfile import build_subfile, serialize_subfile


GLOBAL_HEADER_SIZE = 0x60
ENTRY_HEADER_SIZE = 0x60
MAX_SUBFILES_PER_ENTRY = 4


def _validate_compression_level(compression_level: int) -> None:
    """Check that the requested zlib compression level is supported."""
    if not isinstance(compression_level, int) or not 0 <= compression_level <= 9:
        raise ValueError("compression_level must be an integer from 0 to 9.")


def rebuild_entry(
    entry: DRPEntry,
    compression_level: int = 9,
) -> bytes:
    """Rebuild one Entry without modifying the original object."""

    _validate_compression_level(compression_level)

    if not 0 <= entry.subfile_count <= MAX_SUBFILES_PER_ENTRY:
        raise DRPFormatError(
            f"Unsupported Subfile count: {entry.subfile_count}"
        )

    if entry.subfile_count != len(entry.subfiles):
        raise DRPFormatError(
            "Subfile count does not match the Subfile list."
        )

    if len(entry.raw_header) != ENTRY_HEADER_SIZE:
        raise DRPFormatError(
            "Entry raw header must be exactly 0x60 bytes."
        )

    rebuilt_subfiles = []
    new_offsets = list(entry.file_end_offsets)
    cumulative_offset = 0

    for index, subfile in enumerate(entry.subfiles):
        # Decompress the original Subfile.
        original_data = decompress_subfile(subfile)

        # Build a new Subfile using the selected compression level.
        rebuilt_subfile = build_subfile(
            original_data,
            level=compression_level,
        )

        # Convert it to the DRP storage format.
        raw_subfile = serialize_subfile(rebuilt_subfile)
        rebuilt_subfiles.append(raw_subfile)

        cumulative_offset += len(raw_subfile)
        new_offsets[index] = cumulative_offset

    new_entry_size = ENTRY_HEADER_SIZE + cumulative_offset

    if new_entry_size > 0xFFFFFFFF:
        raise DRPFormatError("Entry is too large for the size field.")

    # Copy the original header and update known fields.
    new_header = bytearray(entry.raw_header)

    # Entry size.
    new_header[0x44:0x48] = new_entry_size.to_bytes(4, "big")

    # Subfile count.
    new_header[0x4A:0x4C] = entry.subfile_count.to_bytes(2, "big")

    # Subfile end offsets.
    for index, offset in enumerate(new_offsets):
        new_header[0x50 + index * 4:0x54 + index * 4] = (
            offset.to_bytes(4, "big")
        )

    return bytes(new_header) + b"".join(rebuilt_subfiles)


def rebuild_archive(
    header: DRPHeader,
    entries: list[DRPEntry],
    compression_level: int = 9,
) -> bytes:
    """Rebuild a complete DRP archive in memory."""

    _validate_compression_level(compression_level)

    if len(header.raw) != GLOBAL_HEADER_SIZE:
        raise DRPFormatError(
            "Global header must be exactly 0x60 bytes."
        )

    if len(entries) > 0xFFFF:
        raise DRPFormatError("Too many Entries for the header.")

    rebuilt_entries = [
        rebuild_entry(entry, compression_level=compression_level)
        for entry in entries
    ]

    new_header = bytearray(header.raw)

    # Entry count.
    new_header[0x16:0x18] = len(entries).to_bytes(2, "big")

    return bytes(new_header) + b"".join(rebuilt_entries)


def write_archive(
    header: DRPHeader,
    entries: list[DRPEntry],
    output_path: str | Path,
    compression_level: int = 9,
) -> Path:
    """Rebuild and write an archive to a new file."""

    _validate_compression_level(compression_level)

    output_path = Path(output_path)

    if output_path.exists():
        raise FileExistsError(
            f"Output file already exists: {output_path}"
        )

    archive_data = rebuild_archive(
        header,
        entries,
        compression_level=compression_level,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(archive_data)

    return output_path
