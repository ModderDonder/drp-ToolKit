"""Read-only scanning of DRP archives."""

from dataclasses import dataclass, field

from drp_toolkit.archive import DRPArchive
from drp_toolkit.detection import FormatDetector
from drp_toolkit.detection.models import DetectionConfidence


@dataclass(slots=True)
class ScannedSubfile:
    entry_index: int
    subfile_index: int
    entry_name: str
    compressed_size: int
    decompressed_size: int
    format_name: str
    extension: str
    confidence: DetectionConfidence
    is_known: bool
    first_bytes: bytes


@dataclass(slots=True)
class ScanReport:
    entry_count: int
    subfiles: list[ScannedSubfile] = field(default_factory=list)

    @property
    def subfile_count(self) -> int:
        return len(self.subfiles)

    @property
    def known_count(self) -> int:
        return sum(item.is_known for item in self.subfiles)

    @property
    def unknown_count(self) -> int:
        return self.subfile_count - self.known_count

    @property
    def format_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}

        for item in self.subfiles:
            name = item.format_name
            counts[name] = counts.get(name, 0) + 1

        return counts


class DRPScanner:
    """Detect the formats of all Subfiles in an archive."""

    def __init__(self, detector: FormatDetector) -> None:
        self.detector = detector

    def scan(self, archive: DRPArchive) -> ScanReport:
        """Scan an archive without modifying its contents."""

        report = ScanReport(entry_count=len(archive.entries))

        for entry_index, entry in enumerate(archive.entries):
            entry_name = (
                entry.name_raw
                .split(b"\x00", 1)[0]
                .decode("utf-8", errors="replace")
            )

            for subfile_index, subfile in enumerate(entry.subfiles):
                data = archive.get_subfile_data(
                    entry_index,
                    subfile_index,
                )

                result = self.detector.detect(data)

                item = ScannedSubfile(
                    entry_index=entry_index,
                    subfile_index=subfile_index,
                    entry_name=entry_name,
                    compressed_size=len(subfile.compressed_data),
                    decompressed_size=len(data),
                    format_name=result.name,
                    extension=result.extension,
                    confidence=result.confidence,
                    is_known=result.is_known,
                    first_bytes=data[:16],
                )

                report.subfiles.append(item)

        return report