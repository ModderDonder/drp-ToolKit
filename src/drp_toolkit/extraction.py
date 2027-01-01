
"""Extraction utilities for DRP archives."""

import re
import zlib
from pathlib import Path

from drp_toolkit.exceptions import DRPFormatError

def decompress_subfile(subfile) -> bytes:
    """Decompress one Subfile and verify its decompressed size."""

    try:
        data = zlib.decompress(subfile.compressed_data)
    except zlib.error as exc:
        raise DRPFormatError(
            f"Failed to decompress Subfile: {exc}"
        ) from exc

    if len(data) != subfile.decompressed_size:
        raise DRPFormatError(
            "Decompressed size mismatch: "
            f"expected {subfile.decompressed_size}, "
            f"got {len(data)}"
        )

    return data

def extract_subfile(
    subfile,
    output_path: str | Path,
    overwrite: bool = False,
) -> Path:
    """Extract one Subfile to a file."""

    output_path = Path(output_path)

    if output_path.exists() and not overwrite:
        raise FileExistsError(output_path)

    data = decompress_subfile(subfile)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)

    return output_path

def _safe_entry_name(name_raw: bytes) -> str:
    """Convert an Entry name into a safe directory name."""

    name = (
        name_raw
        .split(b"\x00", 1)[0]
        .decode("ascii", errors="replace")
    )

    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    name = name.strip("._")

    return name or "unnamed"

def extract_entry(
    entry,
    output_dir: str | Path,
    entry_index: int = 0,
    overwrite: bool = False,
) -> list[Path]:
    """Extract all Subfiles belonging to one Entry."""

    output_dir = Path(output_dir)

    name = _safe_entry_name(entry.name_raw)
    entry_dir = output_dir / f"entry_{entry_index:04d}_{name}"

    extracted_files = []

    for index, subfile in enumerate(entry.subfiles):
        output_path = entry_dir / f"subfile_{index:02d}.bin"

        extracted_path = extract_subfile(
            subfile,
            output_path,
            overwrite=overwrite,
        )

        extracted_files.append(extracted_path)

    return extracted_files

def extract_archive(
    entries,
    output_dir: str | Path,
    overwrite: bool = False,
) -> list[Path]:
    """Extract all Subfiles from all Entries."""

    extracted_files = []

    for entry_index, entry in enumerate(entries):
        files = extract_entry(
            entry,
            output_dir,
            entry_index=entry_index,
            overwrite=overwrite,
        )

        extracted_files.extend(files)

    return extracted_files