
from dataclasses import dataclass
import zlib

from drp_toolkit.structures import DRPHeader, DRPEntry


@dataclass(slots=True)
class ValidationIssue:
    code: str
    message: str
    severity: str = "error"
    entry_index: int | None = None
    subfile_index: int | None = None


@dataclass(slots=True)
class ValidationReport:
    issues: list[ValidationIssue]

    @property
    def is_valid(self) -> bool:
        return not any(
            issue.severity == "error"
            for issue in self.issues
        )

    @property
    def errors(self) -> list[ValidationIssue]:
        return [
            issue for issue in self.issues
            if issue.severity == "error"
        ]

    @property
    def warnings(self) -> list[ValidationIssue]:
        """Return warning-level issues.

        The current validator does not emit warnings; this property is kept
        for callers that handle reports with both severity levels.
        """
        return [
            issue for issue in self.issues
            if issue.severity == "warning"
        ]


def validate_archive(
    header: DRPHeader,
    entries: list[DRPEntry],
) -> ValidationReport:
    """DRPのヘッダー、Entry、Subfileの整合性を検証する。"""

    issues: list[ValidationIssue] = []

    def add_error(
        code: str,
        message: str,
        entry_index: int | None = None,
        subfile_index: int | None = None,
    ) -> None:
        issues.append(
            ValidationIssue(
                code=code,
                message=message,
                severity="error",
                entry_index=entry_index,
                subfile_index=subfile_index,
            )
        )

    # Global Header
    if len(header.raw) != 0x60:
        add_error(
            "INVALID_GLOBAL_HEADER_SIZE",
            f"Global Header size is {len(header.raw):#x}, "
            "expected 0x60.",
        )

    if header.entry_count != len(entries):
        add_error(
            "ENTRY_COUNT_MISMATCH",
            f"Header says {header.entry_count} Entries, "
            f"but {len(entries)} Entries were parsed.",
        )

    # Entries
    for entry_index, entry in enumerate(entries):
        if len(entry.raw_header) not in (0, 0x60):
            add_error(
                "INVALID_ENTRY_HEADER_SIZE",
                f"Entry header size is {len(entry.raw_header):#x}, "
                "expected 0x60.",
                entry_index,
            )

        actual_count = len(entry.subfiles)
        declared_count = entry.subfile_count

        if declared_count != actual_count:
            add_error(
                "SUBFILE_COUNT_MISMATCH",
                f"Header says {declared_count} Subfiles, "
                f"but {actual_count} were parsed.",
                entry_index,
            )

        if not 0 <= declared_count <= 4:
            add_error(
                "INVALID_SUBFILE_COUNT",
                f"Subfile count {declared_count} is outside 0..4.",
                entry_index,
            )

        if len(entry.file_end_offsets) != 4:
            add_error(
                "INVALID_OFFSET_TABLE",
                "FileEndOffsets must contain four values.",
                entry_index,
            )
            continue

        # 検査可能な範囲だけを処理する。
        check_count = min(
            max(declared_count, 0),
            actual_count,
            4,
        )

        previous_offset = 0

        for subfile_index in range(check_count):
            end_offset = entry.file_end_offsets[subfile_index]

            if end_offset <= previous_offset:
                add_error(
                    "INVALID_SUBFILE_OFFSET",
                    f"Subfile end offset {end_offset:#x} "
                    f"is not greater than {previous_offset:#x}.",
                    entry_index,
                    subfile_index,
                )
                previous_offset = end_offset
                continue

            if end_offset % 0x10 != 0:
                add_error(
                    "UNALIGNED_SUBFILE_OFFSET",
                    f"Subfile end offset {end_offset:#x} "
                    "is not 16-byte aligned.",
                    entry_index,
                    subfile_index,
                )

            subfile = entry.subfiles[subfile_index]

            stored_size = (
                4
                + len(subfile.compressed_data)
                + len(subfile.padding)
            )
            offset_size = end_offset - previous_offset

            if stored_size != offset_size:
                add_error(
                    "SUBFILE_STORED_SIZE_MISMATCH",
                    f"Stored data size is {stored_size:#x}, "
                    f"but offset span is {offset_size:#x}.",
                    entry_index,
                    subfile_index,
                )

            # Zlibストリームの完全性を確認する。
            try:
                decompressor = zlib.decompressobj()
                decompressed = decompressor.decompress(
                    subfile.compressed_data
                )
                decompressed += decompressor.flush()

                if not decompressor.eof:
                    add_error(
                        "INCOMPLETE_ZLIB_STREAM",
                        "Zlib stream did not reach its end.",
                        entry_index,
                        subfile_index,
                    )

                if decompressor.unused_data:
                    add_error(
                        "TRAILING_ZLIB_DATA",
                        "Unexpected data exists after the Zlib stream.",
                        entry_index,
                        subfile_index,
                    )

                if decompressor.unconsumed_tail:
                    add_error(
                        "UNCONSUMED_ZLIB_DATA",
                        "Zlib stream contains unconsumed data.",
                        entry_index,
                        subfile_index,
                    )

                if len(decompressed) != subfile.decompressed_size:
                    add_error(
                        "DECOMPRESSED_SIZE_MISMATCH",
                        f"Expected {subfile.decompressed_size} bytes, "
                        f"got {len(decompressed)} bytes.",
                        entry_index,
                        subfile_index,
                    )

            except zlib.error as exc:
                add_error(
                    "INVALID_ZLIB_STREAM",
                    f"Zlib decompression failed: {exc}",
                    entry_index,
                    subfile_index,
                )

            previous_offset = end_offset

        # EntrySizeは、Subfile数とリストが一致し、
        # オフセット表を安全に参照できる場合だけ検査する。
        if (
            0 <= declared_count <= 4
            and declared_count == actual_count
        ):
            last_offset = (
                entry.file_end_offsets[declared_count - 1]
                if declared_count > 0
                else 0
            )
            expected_entry_size = 0x60 + last_offset

            if entry.entry_size != expected_entry_size:
                add_error(
                    "ENTRY_SIZE_MISMATCH",
                    f"EntrySize is {entry.entry_size:#x}, "
                    f"expected {expected_entry_size:#x}.",
                    entry_index,
                )

    return ValidationReport(issues=issues)
