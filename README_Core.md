# drp-Toolkit Core

The Core package is the Python API for parsing, inspecting, extracting, modifying, validating, and rebuilding DRP archives. It lives in `src/drp_toolkit/` and has no third-party runtime dependencies.

> **Format caveat:** The implementation supports the DRP layout currently understood by this project. Unknown header fields are preserved as raw bytes where possible, but are not fully interpreted. CRC behavior is not verified. Do not treat a successful parse or rebuild as proof that an archive is valid for every game or DRP variant.

## Requirements and installation

- Python 3.10 or later
- Python standard library only at runtime

Install from the repository root:

```bash
python -m pip install .
```

For development:

```bash
python -m pip install -e ".[dev]"
```

## Quick start

```python
from drp_toolkit.archive import DRPArchive

archive = DRPArchive.from_file("input.drp")

print(f"Entries: {len(archive.entries)}")
for entry_index, entry in enumerate(archive.entries):
    name = entry.name_raw.split(b"\x00", 1)[0]
    print(f"Entry {entry_index}: {name!r}")

    for subfile_index, subfile in enumerate(entry.subfiles):
        data = archive.get_subfile_data(entry_index, subfile_index)
        print(f"  Subfile {subfile_index}: {len(data)} bytes")
```

The package root currently exposes the version only. Import `DRPArchive` from `drp_toolkit.archive`.

## Data model

The parser returns a `DRPHeader` and a list of `DRPEntry` objects. Each Entry contains `DRPSubfile` objects.

### `DRPHeader`

| Attribute | Meaning |
| --- | --- |
| `raw` | Original 0x60-byte global header. |
| `unknown_14` | Big-endian 16-bit value read at offset 0x14. |
| `entry_count` | Entry count read from the header and synchronized by archive editing. |
| `randxs_seed` | 32-bit value read at offset 0x1C. |

### `DRPEntry`

| Attribute | Meaning |
| --- | --- |
| `name_raw` | Raw 0x40-byte name field. |
| `filetype_a`, `filetype_b` | Two 16-bit file-type fields. |
| `entry_size` | Stored Entry size, including its 0x60-byte header. |
| `unknown_48` | Unknown 16-bit field at offset 0x48. |
| `subfile_count` | Number of Subfiles (currently limited to four). |
| `padding_field` | Unknown 32-bit field at offset 0x4C. |
| `file_end_offsets` | Four 32-bit Subfile end offsets. |
| `subfiles` | Ordered list of `DRPSubfile` objects. |
| `raw_header` | Original 0x60-byte Entry header. |

### `DRPSubfile`

| Attribute | Meaning |
| --- | --- |
| `decompressed_size` | Expected uncompressed byte count from the Subfile size field. |
| `compressed_data` | Zlib stream bytes, excluding the size field and padding. |
| `padding` | Bytes following the Zlib stream in the stored Subfile. |
| `raw_data` | Original complete stored Subfile segment, when parsed or built. |

The archive header, Entry, and Subfile structures are mutable dataclasses with slots. Format-definition, signature, and detection-result records are frozen dataclasses; note that the format-definition's `descriptions` field is a regular dictionary.

## Reading archives

`DRPArchive.from_file(path)` reads a file and parses it. `DRPArchive.from_bytes(data)` parses an in-memory byte string.

```python
from drp_toolkit.archive import DRPArchive

archive = DRPArchive.from_file("input.drp")
entry = archive.get_entry(0)
subfile = archive.get_subfile(0, 0)
raw_content = archive.get_subfile_data(0, 0)
```

- `get_entry(entry_index)` returns an Entry.
- `get_subfile(entry_index, subfile_index)` returns a Subfile.
- `get_subfile_data(entry_index, subfile_index)` decompresses the Subfile and verifies its declared decompressed size.

Indices are zero-based. Invalid indices raise `IndexError`; non-integer indices raise `TypeError`.

## Editing archives

The high-level editing methods update related Entry/header metadata as part of the operation.

### Subfile operations

```python
# Replace an existing Subfile with new decompressed bytes.
archive.replace_subfile(0, 0, b"replacement data")

# Append a Subfile, or insert it at a chosen index.
archive.add_subfile(0, b"new content")
archive.add_subfile(0, b"inserted content", index=0)

# Remove or reorder Subfiles.
removed = archive.remove_subfile(0, 1)
archive.move_subfile(0, from_index=0, to_index=1)
```

`replace_subfile` and `add_subfile` accept optional Zlib `level` (0–9) and one-byte `padding_byte` arguments. An Entry may contain at most four Subfiles.

### Entry operations

```python
# Add a deep copy of an Entry.
archive.add_entry(source_entry)
archive.add_entry(source_entry, index=0)

# Replace an Entry with a deep copy.
archive.replace_entry(0, source_entry)

# Remove or reorder Entries.
removed_entry = archive.remove_entry(1)
archive.move_entry(from_index=0, to_index=1)
```

Entry insertion and replacement validate the supplied Entry and copy it before storing it. The global Entry count is synchronized. The implementation enforces the 16-bit Entry-count limit.

## Rebuilding and saving

```python
# Build the complete archive in memory.
rebuilt = archive.to_bytes(compression_level=9)

# Save to a new path.
archive.save("rebuilt.drp", compression_level=9)
```

The compression level must be an integer from 0 to 9. Rebuilding reconstructs each Subfile from its decompressed contents and recompresses it, so the resulting compressed bytes may differ from the source. Unknown header bytes are based on the retained raw header; known count, size, and offset fields are updated.

`save()` creates parent directories as needed but refuses to overwrite an existing output file. Keep a separate copy of the original archive.

## Lower-level parsing and writing

The high-level `DRPArchive` class delegates to lower-level modules:

- `drp_toolkit.parser.DRPParser.parse(data)` returns `(header, entries)`.
- `drp_toolkit.writer.rebuild_entry(entry, compression_level=9)` rebuilds one Entry.
- `drp_toolkit.writer.rebuild_archive(header, entries, compression_level=9)` returns archive bytes.
- `drp_toolkit.writer.write_archive(header, entries, output_path, compression_level=9)` writes a new archive.
- `drp_toolkit.subfile.build_subfile(data, level=9, padding_byte=b"\x00")` builds a compressed, aligned Subfile.
- `drp_toolkit.subfile.serialize_subfile(subfile)` serializes a Subfile object.
- `drp_toolkit.extraction.decompress_subfile(subfile)` decompresses and checks the declared size.

The current stored Subfile representation uses a four-byte big-endian decompressed-size field, followed by a Zlib stream and padding. The builder aligns serialized Subfiles to 16-byte boundaries.

## Extraction helpers

```python
from drp_toolkit.archive import DRPArchive
from drp_toolkit.extraction import extract_subfile, extract_entry, extract_archive

archive = DRPArchive.from_file("input.drp")

# Extract one Subfile.
extract_subfile(archive.get_subfile(0, 0), "output/subfile.bin")

# Extract all Subfiles in one Entry.
extract_entry(archive.entries[0], "output", entry_index=0)

# Extract every Subfile in the archive.
extract_archive(archive.entries, "output")
```

The helper functions accept `overwrite=False` by default. When overwrite is disabled, an existing target raises `FileExistsError`. These helpers use generic `.bin` filenames; format-aware naming and selection are provided by the scanning/CLI workflow.

## Validation

```python
from drp_toolkit.archive import DRPArchive
from drp_toolkit.validation import validate_archive

archive = DRPArchive.from_file("input.drp")
report = validate_archive(archive.header, archive.entries)

print("Valid:", report.is_valid)
for issue in report.issues:
    print(issue.severity, issue.code, issue.message)
```

`ValidationReport` contains an `issues` list and exposes:

- `is_valid`: true when no issue has severity `error`.
- `errors`: error-level issues.
- `warnings`: warning-level issues (the current validator does not emit warnings).

Validation checks header length, Entry count, Entry header size, Subfile counts, offset-table consistency, 16-byte offset alignment, stored sizes, Zlib stream integrity, decompressed sizes, and Entry size. It does not verify unknown fields or CRC behavior and should not be treated as a complete specification-level validator.

## Analysis utilities

The `drp_toolkit.analysis` module provides:

- `summarize_filetypes(entries)`: counts Entries grouped by `filetype_a` and `filetype_b`.
- `summarize_subfiles(entries)`: aggregate and per-Entry compressed, decompressed, and stored sizes, plus compression ratios.
- `analyze_subfiles(entries)`: per-Subfile size statistics.

These functions return ordinary dictionaries/lists suitable for display or further processing.

## Format detection and scanning

Format detection is based on configurable byte signatures, not automatic deep inspection of every embedded format.

```python
from drp_toolkit.archive import DRPArchive
from drp_toolkit.detection import FormatDetector
from drp_toolkit.detection.registry import FormatRegistry
from drp_toolkit.scanner import DRPScanner

registry = FormatRegistry("formats")
definitions = registry.load()
detector = FormatDetector(definitions)

archive = DRPArchive.from_file("input.drp")
report = DRPScanner(detector).scan(archive)

print(report.entry_count, report.subfile_count)
print(report.known_count, report.unknown_count)
print(report.format_counts)
```

### Registry selection

`FormatRegistry(directory="formats")` discovers JSON files directly inside its directory. Its `select_files()` and `load()` methods accept:

- `disable`: registered filenames/paths to exclude.
- `add`: additional JSON files to load.
- `only`: load only the specified files; cannot be combined with `disable` or `add`.

Definition names must be unique across the combined set, ignoring case. A bare filename is resolved relative to the registry directory; paths containing a directory component are resolved as supplied.

### Definition schema

Each definition file has a root object with `version: 1` and a `formats` array. A format definition requires a non-empty `name`, an extension beginning with a dot, and a non-empty `signatures` array. Each signature has a non-negative integer `offset` and a non-empty hexadecimal `bytes` string.

Optional fields are `category` (default `unknown`), `confidence` (`high`, `medium`, or `low`; default `medium`), integer `priority` (default 100), language-keyed `descriptions`, string-array `references`, and string `notes`.

All signatures belonging to a definition must match at their exact offsets. Wildcards and masks are not supported by the current loader.

### Scan results

Each `ScannedSubfile` records its zero-based Entry/Subfile indices, Entry name, compressed and decompressed sizes, detected name and extension, confidence, known/unknown status, and up to the first 16 decompressed bytes.

Unknown Subfiles use the name `Unknown`, extension `.bin`, and confidence `none`.

## Shared scan workflow and JSON reports

`drp_toolkit.workflow.scan_archive(path, registry, selection)` loads the selected definitions, reads the archive, and returns an `(archive, report)` pair.

`drp_toolkit.reporting.report_to_dict(report)` converts a scan report to a JSON-compatible dictionary. `save_report_json(report, output_path)` writes it as UTF-8 JSON. The report contains a `summary` object and a `subfiles` array; see [README_CLI.md](README_CLI.md) for the field list.

Format-selection profiles are handled by `drp_toolkit.profiles.read_profile(path)` and `save_profile(path, selection)`. Saving creates a new file and does not overwrite an existing one.

## Exceptions and defensive behavior

The package uses standard exceptions such as `TypeError`, `ValueError`, `IndexError`, `FileNotFoundError`, and `FileExistsError`, along with project exceptions including `DRPFormatError` and `DRPBoundsError`. Invalid structures, unsupported Subfile counts, truncated data, invalid Zlib streams, and inconsistent sizes can cause parsing or rebuilding to fail.

## Testing

Run the test suite and linter from the repository root:

```bash
pytest
ruff check .
```

## Related documentation

- [Project overview](README.md)
- [CLI reference](README_CLI.md)
- [DRP format research notes](docs/format-spec.md)
