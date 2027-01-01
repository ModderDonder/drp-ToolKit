"""Shared archive scanning workflow for application clients."""

from pathlib import Path

from drp_toolkit.archive import DRPArchive
from drp_toolkit.detection import FormatDetector
from drp_toolkit.detection.registry import FormatRegistry
from drp_toolkit.scanner import DRPScanner, ScanReport


def scan_archive(path: Path, registry: FormatRegistry, selection: dict
                 ) -> tuple[DRPArchive, ScanReport]:
    """Load selected definitions and scan an archive."""
    formats = registry.load(**selection)
    archive = DRPArchive.from_file(path)
    return archive, DRPScanner(FormatDetector(formats)).scan(archive)
