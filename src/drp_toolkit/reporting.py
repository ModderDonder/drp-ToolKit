"""Serialization of scan reports for CLI and other clients."""

import json
from pathlib import Path

from drp_toolkit.scanner import ScanReport


def report_to_dict(report: ScanReport) -> dict:
    """Convert a scan report to a JSON-compatible dictionary."""

    return {
        "summary": {
            "entry_count": report.entry_count,
            "subfile_count": report.subfile_count,
            "known_count": report.known_count,
            "unknown_count": report.unknown_count,
            "format_counts": report.format_counts,
        },
        "subfiles": [
            {
                "entry_index": item.entry_index,
                "subfile_index": item.subfile_index,
                "entry_name": item.entry_name,
                "compressed_size": item.compressed_size,
                "decompressed_size": item.decompressed_size,
                "format_name": item.format_name,
                "extension": item.extension,
                "confidence": item.confidence,
                "is_known": item.is_known,
                "first_bytes": item.first_bytes.hex(" "),
            }
            for item in report.subfiles
        ],
    }


def save_report_json(
    report: ScanReport,
    output_path: Path,
) -> None:
    """Save a scan report as UTF-8 JSON."""

    data = report_to_dict(report)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )
        file.write("\n")
