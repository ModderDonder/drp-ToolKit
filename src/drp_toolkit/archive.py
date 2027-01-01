
"""High-level archive object."""

from pathlib import Path
from copy import deepcopy
from drp_toolkit.exceptions import DRPFormatError
from drp_toolkit.extraction import decompress_subfile
from drp_toolkit.structures import DRPEntry, DRPHeader, DRPSubfile
from drp_toolkit.subfile import build_subfile, serialize_subfile
from drp_toolkit.writer import rebuild_archive, write_archive


class DRPArchive:
    """High-level interface for reading and editing DRP archives."""

    def __init__(
        self,
        header: DRPHeader,
        entries: list[DRPEntry],
    ) -> None:
        if not isinstance(header, DRPHeader):
            raise TypeError("header must be a DRPHeader")

        if not isinstance(entries, list):
            raise TypeError("entries must be a list")

        if not all(isinstance(entry, DRPEntry) for entry in entries):
            raise TypeError("all entries must be DRPEntry objects")

        if header.entry_count != len(entries):
            raise DRPFormatError(
                "Header Entry count does not match the Entries list."
            )

        self.header = header
        self.entries = entries

    @classmethod
    def from_bytes(cls, data: bytes) -> "DRPArchive":
        """Parse an archive from bytes."""

        from drp_toolkit.parser import DRPParser

        header, entries = DRPParser.parse(data)
        return cls(header, entries)

    @classmethod
    def from_file(cls, path: str | Path) -> "DRPArchive":
        """Load and parse an archive from a file."""

        path = Path(path)
        return cls.from_bytes(path.read_bytes())

    def get_entry(self, entry_index: int) -> DRPEntry:
        """Get an Entry by index."""

        self._check_index(entry_index, len(self.entries), "Entry")
        return self.entries[entry_index]

    def get_subfile(
        self,
        entry_index: int,
        subfile_index: int,
    ) -> DRPSubfile:
        """Get a Subfile by Entry and Subfile index."""

        entry = self.get_entry(entry_index)

        self._check_index(
            subfile_index,
            len(entry.subfiles),
            "Subfile",
        )

        return entry.subfiles[subfile_index]

    def get_subfile_data(
        self,
        entry_index: int,
        subfile_index: int,
    ) -> bytes:
        """Get decompressed Subfile data."""

        subfile = self.get_subfile(entry_index, subfile_index)
        return decompress_subfile(subfile)

    def replace_subfile(
        self,
        entry_index: int,
        subfile_index: int,
        new_data: bytes,
        level: int = 9,
        padding_byte: bytes = b"\x00",
    ) -> DRPSubfile:
        """Replace a Subfile with new decompressed data."""

        entry = self.get_entry(entry_index)

        self._check_index(
            subfile_index,
            len(entry.subfiles),
            "Subfile",
        )

        # Build and validate the replacement before changing the Entry.
        new_subfile = build_subfile(
            new_data,
            level=level,
            padding_byte=padding_byte,
        )
        new_subfiles = list(entry.subfiles)
        new_subfiles[subfile_index] = new_subfile
        self._sync_entry_layout(entry, new_subfiles)

        return new_subfile


    def add_subfile(
        self,
        entry_index: int,
        new_data: bytes,
        index: int | None = None,
        level: int = 9,
        padding_byte: bytes = b"\x00",
    ) -> DRPSubfile:
        """Add a new Subfile using decompressed data."""

        entry = self.get_entry(entry_index)

        if len(entry.subfiles) >= 4:
            raise DRPFormatError(
                "An Entry cannot contain more than 4 Subfiles."
            )

        if index is None:
            index = len(entry.subfiles)

        self._check_insert_index(
            index,
            len(entry.subfiles),
            "Subfile",
        )

        # Build and validate the updated layout before changing the Entry.
        new_subfile = build_subfile(
            new_data,
            level=level,
            padding_byte=padding_byte,
        )
        new_subfiles = list(entry.subfiles)
        new_subfiles.insert(index, new_subfile)
        self._sync_entry_layout(entry, new_subfiles)

        return new_subfile

    def remove_subfile(
        self,
        entry_index: int,
        subfile_index: int,
    ) -> DRPSubfile:
        """Remove a Subfile and return the removed object."""

        entry = self.get_entry(entry_index)

        self._check_index(
            subfile_index,
            len(entry.subfiles),
            "Subfile",
        )

        new_subfiles = list(entry.subfiles)
        removed = new_subfiles.pop(subfile_index)
        self._sync_entry_layout(entry, new_subfiles)

        return removed

    def move_subfile(
        self,
        entry_index: int,
        from_index: int,
        to_index: int,
    ) -> None:
        """Move a Subfile to another position."""

        entry = self.get_entry(entry_index)

        self._check_index(
            from_index,
            len(entry.subfiles),
            "Subfile",
        )
        self._check_index(
            to_index,
            len(entry.subfiles),
            "Subfile",
        )

        if from_index == to_index:
            return

        new_subfiles = list(entry.subfiles)
        subfile = new_subfiles.pop(from_index)
        new_subfiles.insert(to_index, subfile)
        self._sync_entry_layout(entry, new_subfiles)

    def add_entry(
        self,
        entry: DRPEntry,
        index: int | None = None,
    ) -> DRPEntry:
        """Add a copy of an Entry at the specified position."""

        self._validate_entry(entry)

        if index is None:
            index = len(self.entries)

        self._check_insert_index(index, len(self.entries))
        if len(self.entries) >= 0xFFFF:
            raise DRPFormatError("Too many Entries for the header.")

        new_entry = deepcopy(entry)
        self._sync_entry_layout(new_entry, list(new_entry.subfiles))
        self.entries.insert(index, new_entry)
        self._sync_entry_count()

        return new_entry

    def remove_entry(self, entry_index: int) -> DRPEntry:
        """Remove an Entry and return the removed object."""

        self._check_index(entry_index, len(self.entries), "Entry")

        removed = self.entries.pop(entry_index)
        self._sync_entry_count()

        return removed

    def move_entry(
        self,
        from_index: int,
        to_index: int,
    ) -> None:
        """Move an Entry to another position."""

        self._check_index(from_index, len(self.entries), "Entry")
        self._check_index(to_index, len(self.entries), "Entry")

        if from_index == to_index:
            return

        entry = self.entries.pop(from_index)
        self.entries.insert(to_index, entry)

        self._sync_entry_count()

    def replace_entry(
        self,
        entry_index: int,
        new_entry: DRPEntry,
    ) -> DRPEntry:
        """Replace an Entry with a copy of another Entry."""

        self._check_index(entry_index, len(self.entries), "Entry")
        self._validate_entry(new_entry)

        replacement = deepcopy(new_entry)
        self._sync_entry_layout(replacement, list(replacement.subfiles))
        self.entries[entry_index] = replacement

        self._sync_entry_count()

        return replacement

    def _sync_entry_count(self) -> None:
        """Synchronize the Entry count in the header object and raw header."""

        count = len(self.entries)
        if count > 0xFFFF:
            raise DRPFormatError("Too many Entries for the header.")

        self.header.entry_count = count
        if len(self.header.raw) == 0x60:
            raw_header = bytearray(self.header.raw)
            raw_header[0x16:0x18] = count.to_bytes(2, "big")
            self.header.raw = bytes(raw_header)

    @staticmethod
    def _sync_entry_layout(
        entry: DRPEntry,
        subfiles: list[DRPSubfile],
    ) -> None:
        """Update all Entry metadata derived from its Subfile list.

        The new layout is calculated before mutating the Entry so a failure
        leaves its previous Subfile list and metadata intact.
        """

        if len(subfiles) > 4:
            raise DRPFormatError("An Entry cannot contain more than 4 Subfiles.")

        if len(entry.raw_header) != 0x60:
            raise DRPFormatError(
                "Entry raw header must be exactly 0x60 bytes."
            )

        offsets = []
        stored_size = 0
        for subfile in subfiles:
            stored_size += len(serialize_subfile(subfile))
            if stored_size > 0xFFFFFFFF:
                raise DRPFormatError("Entry is too large for the offset fields.")
            offsets.append(stored_size)

        offsets.extend([0] * (4 - len(offsets)))
        entry_size = 0x60 + stored_size
        if entry_size > 0xFFFFFFFF:
            raise DRPFormatError("Entry is too large for the size field.")

        raw_header = bytearray(entry.raw_header)
        raw_header[0x44:0x48] = entry_size.to_bytes(4, "big")
        raw_header[0x4A:0x4C] = len(subfiles).to_bytes(2, "big")
        for index, offset in enumerate(offsets):
            start = 0x50 + index * 4
            raw_header[start:start + 4] = offset.to_bytes(4, "big")

        entry.subfiles[:] = subfiles
        entry.subfile_count = len(subfiles)
        entry.file_end_offsets = (
            offsets[0],
            offsets[1],
            offsets[2],
            offsets[3],
        )
        entry.entry_size = entry_size
        entry.raw_header = bytes(raw_header)

    @staticmethod
    def _check_insert_index(
        index: int,
        length: int,
        label: str = "Entry",
    ) -> None:
        """Validate an insertion index."""

        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError(f"{label} index must be an integer")

        if index < 0 or index > length:
            raise IndexError(
                f"{label} insertion index {index} is out of range "
                f"(available: 0 to {length})"
            )

    @staticmethod
    def _validate_entry(entry: DRPEntry) -> None:
        """Validate an Entry before adding or replacing it."""

        if not isinstance(entry, DRPEntry):
            raise TypeError("entry must be a DRPEntry")

        if not 0 <= entry.subfile_count <= 4:
            raise DRPFormatError("Unsupported Subfile count.")

        if entry.subfile_count != len(entry.subfiles):
            raise DRPFormatError(
                "Subfile count does not match the Subfile list."
            )

        if len(entry.raw_header) != 0x60:
            raise DRPFormatError(
                "Entry raw header must be exactly 0x60 bytes."
            )

        if len(entry.file_end_offsets) != 4:
            raise DRPFormatError(
                "Entry offset table must contain four values."
            )

        if not all(
            isinstance(subfile, DRPSubfile)
            for subfile in entry.subfiles
        ):
            raise DRPFormatError(
                "All Subfiles must be DRPSubfile objects."
            )

    def to_bytes(self, compression_level: int = 9) -> bytes:
        """Rebuild the archive and return its bytes.

        Args:
            compression_level: Zlib compression level from 0 to 9.
                Defaults to 9 (maximum compression).
        """

        return rebuild_archive(
            self.header,
            self.entries,
            compression_level=compression_level,
        )

    def save(
        self,
        output_path: str | Path,
        compression_level: int = 9,
    ) -> Path:
        """Rebuild and save the archive to a new file.

        Args:
            output_path: Destination path. Existing files are not overwritten.
            compression_level: Zlib compression level from 0 to 9.
                Defaults to 9 (maximum compression).
        """

        return write_archive(
            self.header,
            self.entries,
            output_path,
            compression_level=compression_level,
        )

    @staticmethod
    def _check_index(
        index: int,
        length: int,
        label: str,
    ) -> None:
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError(f"{label} index must be an integer")

        if index < 0 or index >= length:
            raise IndexError(
                f"{label} index {index} is out of range "
                f"(available: 0 to {length - 1})"
            )