"""Selection and extraction of scanned subfiles."""

import json
import re
from pathlib import Path

from drp_toolkit.extraction import extract_subfile


def parse_selector(value: str) -> tuple[int, int]:
    if not re.fullmatch(r"[0-9]+:[0-9]+", value):
        raise ValueError(f"Invalid selector {value!r}; use ENTRY:SUBFILE")
    a, b = value.split(":")
    return int(a), int(b)


def extraction_extension(extension: str, all_bin: bool = False) -> str:
    """Use the detected extension, or .bin for unknown/forced output."""
    if all_bin or not extension:
        return ".bin"
    if not re.fullmatch(r"\.[A-Za-z0-9_-]+", extension):
        raise ValueError(f"Invalid output extension: {extension!r}")
    return extension


def entry_folder_name(entry_index: int, entry_name: str | None) -> str:
    """Build a Windows-safe folder name from the entry index and name."""
    name = (entry_name or "").split("\x00", 1)[0]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = name.strip(" .")
    # Limit the UTF-8 byte length, leaving room for the numeric prefix.
    name = name.encode("utf-8", errors="replace")[:100].decode("utf-8", errors="ignore").rstrip(" .")
    return f"{entry_index:04d}_{name or 'unnamed'}"


def available_path(path: Path) -> Path:
    """Choose an unused name, preserving the extension."""
    candidate = path
    number = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = path.with_name(f"{path.stem}_{number:03d}{path.suffix}")
        number += 1
    return candidate



def extract_selected(archive, report, *, archive_path: Path, output_dir: Path,
                     selectors=(), extract_unknown=False, filter_format=(),
                     all_bin=False, protected=()):
    """Extract selected subfiles and return output paths and metadata path."""
    protected = {Path(p).resolve() for p in protected} | {archive_path.resolve()}
    lookup = {(s.entry_index, s.subfile_index): s for s in report.subfiles}
    keys = {parse_selector(v) for v in selectors}
    missing = keys - lookup.keys()
    if missing:
        raise ValueError(f"Subfiles not found: {sorted(missing)}")
    if extract_unknown:
        keys.update(k for k, s in lookup.items() if not s.is_known)
    if filter_format:
        names = {n.casefold() for n in filter_format}
        keys.update(k for k, s in lookup.items() if s.format_name.casefold() in names)
    metadata = []
    for entry, sub in sorted(keys):
        item = lookup[(entry, sub)]
        ext = extraction_extension(item.extension, all_bin)
        folder = entry_folder_name(entry, getattr(item, "entry_name", None))
        target = output_dir / folder / f"subfile_{sub:02d}{ext}"
        target = available_path(target)
        if target.resolve() in protected:
            raise ValueError("Extraction would overwrite an input or report")
        item = lookup[(entry, sub)]
        path = extract_subfile(archive.get_subfile(entry, sub), target)
        metadata.append({
            "entry_index": entry,
            "subfile_index": sub,
            "entry_name": getattr(item, "entry_name", None),
            "format_name": item.format_name,
            "extension": ext,
            "output_file": str(Path(path).relative_to(output_dir)),
            "decompressed_size": getattr(item, "decompressed_size", None),
        })

    output_dir.mkdir(parents=True, exist_ok=True)
    metadata_path = available_path(output_dir / "extraction_metadata.json")
    with metadata_path.open("x", encoding="utf-8") as f:
        json.dump({"archive": str(archive_path), "files": metadata}, f,
                  ensure_ascii=False, indent=2)
        f.write("\n")
    return [output_dir / item["output_file"] for item in metadata], metadata_path
