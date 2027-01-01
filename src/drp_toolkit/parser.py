
"""Read-only parser for the currently understood DRP archive layout."""

from __future__ import annotations

import zlib

from .exceptions import DRPBoundsError, DRPFormatError
from .structures import DRPEntry, DRPHeader, DRPSubfile


GLOBAL_HEADER_SIZE = 0x60
ENTRY_HEADER_SIZE = 0x60
MAX_SUBFILES_PER_ENTRY = 4


class DRPParser:
    """Parse DRP archives without modifying the input data."""

    @staticmethod
    def parse(data: bytes) -> tuple[DRPHeader, list[DRPEntry]]:
        """Parse archive bytes and return its header and entries.

        Unknown header fields are retained in the raw header bytes.
        The CRC and unknown fields are not interpreted or verified.
        """
        if not isinstance(data, bytes):
            raise TypeError("data must be bytes")

        if len(data) < GLOBAL_HEADER_SIZE:
            raise DRPBoundsError(
                "File is smaller than the global DRP header (0x60 bytes)."
            )

        header_raw = data[:GLOBAL_HEADER_SIZE]
        unknown_14 = int.from_bytes(data[0x14:0x16], "big")
        entry_count = int.from_bytes(data[0x16:0x18], "big")
        randxs_seed = int.from_bytes(data[0x1C:0x20], "big")

        header = DRPHeader(
            raw=header_raw,
            unknown_14=unknown_14,
            entry_count=entry_count,
            randxs_seed=randxs_seed,
        )

        entries: list[DRPEntry] = []
        cursor = GLOBAL_HEADER_SIZE

        for entry_index in range(entry_count):
            if cursor + ENTRY_HEADER_SIZE > len(data):
                raise DRPBoundsError(
                    f"Entry {entry_index}: header exceeds file boundaries."
                )

            raw_header = data[cursor : cursor + ENTRY_HEADER_SIZE]

            name_raw = raw_header[0x00:0x40]
            filetype_a = int.from_bytes(raw_header[0x40:0x42], "big")
            filetype_b = int.from_bytes(raw_header[0x42:0x44], "big")
            entry_size = int.from_bytes(raw_header[0x44:0x48], "big")
            unknown_48 = int.from_bytes(raw_header[0x48:0x4A], "big")
            subfile_count = int.from_bytes(raw_header[0x4A:0x4C], "big")
            padding_field = int.from_bytes(raw_header[0x4C:0x50], "big")

            file_end_offsets = tuple(
                int.from_bytes(raw_header[offset : offset + 4], "big")
                for offset in (0x50, 0x54, 0x58, 0x5C)
            )

            if subfile_count > MAX_SUBFILES_PER_ENTRY:
                raise DRPFormatError(
                    f"Entry {entry_index}: unsupported subfile count "
                    f"{subfile_count}."
                )

            if entry_size < ENTRY_HEADER_SIZE:
                raise DRPFormatError(
                    f"Entry {entry_index}: entry size is smaller than "
                    "its header."
                )

            entry_end = cursor + entry_size
            if entry_end > len(data):
                raise DRPBoundsError(
                    f"Entry {entry_index}: entry exceeds file boundaries."
                )

            data_start = cursor + ENTRY_HEADER_SIZE
            data_length = entry_size - ENTRY_HEADER_SIZE

            used_offsets = file_end_offsets[:subfile_count]

            previous_offset = 0
            for subfile_index, end_offset in enumerate(used_offsets):
                if end_offset < previous_offset:
                    raise DRPFormatError(
                        f"Entry {entry_index}, subfile {subfile_index}: "
                        "end offsets are not monotonic."
                    )

                if end_offset > data_length:
                    raise DRPBoundsError(
                        f"Entry {entry_index}, subfile {subfile_index}: "
                        "end offset exceeds entry data."
                    )

                previous_offset = end_offset

            expected_end = (
                ENTRY_HEADER_SIZE
                + (used_offsets[-1] if used_offsets else 0)
            )
            if entry_size != expected_end:
                raise DRPFormatError(
                    f"Entry {entry_index}: entry_size does not match "
                    "the final subfile offset."
                )

            subfiles: list[DRPSubfile] = []
            previous_offset = 0

            for subfile_index, end_offset in enumerate(used_offsets):
                segment_start = data_start + previous_offset
                segment_end = data_start + end_offset
                segment = data[segment_start:segment_end]

                if len(segment) < 4:
                    raise DRPBoundsError(
                        f"Entry {entry_index}, subfile {subfile_index}: "
                        "segment is too short for the size field."
                    )

                decompressed_size = int.from_bytes(segment[:4], "big")
                compressed_and_padding = segment[4:]

                decompressor = zlib.decompressobj()

                try:
                    decompressed_data = decompressor.decompress(
                        compressed_and_padding
                    )
                    decompressed_data += decompressor.flush()
                except zlib.error as exc:
                    raise DRPFormatError(
                        f"Entry {entry_index}, subfile {subfile_index}: "
                        f"invalid Zlib stream: {exc}"
                    ) from exc

                if not decompressor.eof:
                    raise DRPFormatError(
                        f"Entry {entry_index}, subfile {subfile_index}: "
                        "incomplete Zlib stream."
                    )

                if decompressor.unconsumed_tail:
                    raise DRPFormatError(
                        f"Entry {entry_index}, subfile {subfile_index}: "
                        "Zlib stream has unconsumed data."
                    )

                padding = decompressor.unused_data

                if len(decompressed_data) != decompressed_size:
                    raise DRPFormatError(
                        f"Entry {entry_index}, subfile {subfile_index}: "
                        f"declared decompressed size is "
                        f"{decompressed_size}, actual size is "
                        f"{len(decompressed_data)}."
                    )

                compressed_data = compressed_and_padding[: (
                    len(compressed_and_padding) - len(padding)
                )]

                subfiles.append(
                    DRPSubfile(
                        decompressed_size=decompressed_size,
                        compressed_data=compressed_data,
                        padding=padding,
                        raw_data=segment,
                    )
                )

                previous_offset = end_offset

            entries.append(
                DRPEntry(
                    name_raw=name_raw,
                    filetype_a=filetype_a,
                    filetype_b=filetype_b,
                    entry_size=entry_size,
                    unknown_48=unknown_48,
                    subfile_count=subfile_count,
                    padding_field=padding_field,
                    file_end_offsets=file_end_offsets,
                    subfiles=subfiles,
                    raw_header=raw_header,
                )
            )

            cursor = entry_end

        return header, entries
