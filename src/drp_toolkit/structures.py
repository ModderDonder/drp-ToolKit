"""Core data structures. Unknown fields are retained verbatim."""

from dataclasses import dataclass, field


@dataclass(slots=True)
class DRPSubfile:
    decompressed_size: int
    compressed_data: bytes
    padding: bytes = b""
    raw_data: bytes = b""


@dataclass(slots=True)
class DRPEntry:
    name_raw: bytes
    filetype_a: int
    filetype_b: int
    entry_size: int
    unknown_48: int
    subfile_count: int
    padding_field: int
    file_end_offsets: tuple[int, int, int, int]
    subfiles: list[DRPSubfile] = field(default_factory=list)
    raw_header: bytes = b""


@dataclass(slots=True)
class DRPHeader:
    raw: bytes
    unknown_14: int
    entry_count: int
    randxs_seed: int
