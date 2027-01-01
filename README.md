# drp-Toolkit

**A Python toolkit for inspecting, extracting, analyzing, modifying, and rebuilding DRP archives associated with *Taiko no Tatsujin Wii U*.**

drp-Toolkit provides a reusable Python Core library and a command-line interface (CLI). It parses the currently understood DRP archive layout, exposes Entries and compressed Subfiles, detects embedded file formats from configurable byte signatures, and supports archive editing and rebuilding.

> **Research status:** The DRP format is still being investigated. Some header fields and behaviors, including CRC-related details, are not interpreted or verified. Successful parsing, validation, or rebuilding does not guarantee compatibility with every DRP variant.

## Capabilities

- Read DRP archives from files or in-memory bytes.
- Inspect Entries, Subfiles, names, file-type fields, sizes, and offsets.
- Decompress and extract Subfiles or complete Entries/archives.
- Detect embedded formats using one or more JSON signature-definition files.
- Scan archives and produce structured reports, including unknown Subfiles.
- Replace, add, remove, and reorder Entries and Subfiles through the Core API.
- Rebuild archives in memory or save them to a new file.
- Validate structural consistency and Zlib streams.
- Use the CLI to scan, select formats, save profiles, export JSON reports, and extract selected Subfiles.

## Compatibility

The DRP layout handled by this project has been confirmed through research on:

- *Taiko no Tatsujin Wii U: Atsumete ☆ Tomodachi Daisakusen!* (Japanese region).

Testing has primarily used the Japanese-region release on actual Wii U hardware. Compatibility with other *Taiko no Tatsujin* titles, other regions, or emulators has not been established. Please report reproducible compatibility findings through GitHub Issues.

## Requirements

- Python 3.10 or later
- No third-party runtime dependencies for the Core library and CLI
- The optional desktop GUI requires PySide6 (see [GUI documentation](UI/V1/README.md))

Development tools:

- pytest
- ruff

## Installation

Clone the repository and install it from its root:

```bash
git clone https://github.com/ModderDonder/drp-Toolkit.git
cd drp-Toolkit
python -m pip install .
```

For editable installation with development tools:

```bash
python -m pip install -e ".[dev]"
```

The package installs the `drp` command.

## Quick start

### Command line

Scan an archive:

```bash
drp path/to/archive.drp
```

List available format-definition files:

```bash
drp --list-formats
```

The scan prints an archive summary and format counts, reports unknown Subfiles, and writes a JSON report beside the input archive by default. See [README_CLI.md](README_CLI.md) for options and examples.

### Desktop GUI

The PySide6 desktop application is available in `UI/V1`:

```bash
python -m pip install -r UI/V1/requirements.txt
python UI/V1/main.py
```

See [UI/V1/README.md](UI/V1/README.md) for the workspace, editing, scanning, and export workflows.

### Python API

```python
from drp_toolkit.archive import DRPArchive

archive = DRPArchive.from_file("archive.drp")

print(f"Entries: {len(archive.entries)}")
for entry_index, entry in enumerate(archive.entries):
    print(f"Entry {entry_index}: {entry.name_raw!r}")
    for subfile_index, subfile in enumerate(entry.subfiles):
        data = archive.get_subfile_data(entry_index, subfile_index)
        print(f"  Subfile {subfile_index}: {len(data)} bytes")
```

See [README_Core.md](README_Core.md) for the archive model and API examples.

## Project layout

```text
.
├── docs/                  # Format research notes
├── UI/V1/                 # PySide6 desktop application
├── formats/               # JSON format signatures
├── src/drp_toolkit/
│   ├── detection/         # Definition loading, registry, and detection
│   ├── archive.py         # High-level archive editing API
│   ├── parser.py          # DRP parser
│   ├── writer.py          # Archive rebuilding and writing
│   ├── structures.py      # Header, Entry, and Subfile data classes
│   ├── subfile.py         # Subfile construction and serialization
│   ├── extraction.py      # Decompression and extraction helpers
│   ├── validation.py      # Structural and stream validation
│   ├── analysis.py        # Size and file-type statistics
│   ├── scanner.py         # Format scanning
│   ├── selection.py       # Scan-result selection and extraction
│   ├── profiles.py        # Format-selection profiles
│   ├── reporting.py       # JSON report serialization
│   ├── workflow.py        # Shared scanning workflow
│   └── cli.py             # CLI entry point
├── tests/                 # Automated tests
└── pyproject.toml
```

## Documentation

| Document                                   | Contents                                                |
| ------------------------------------------ | ------------------------------------------------------- |
| [README.md](README.md)                     | Project overview, installation, and quick start         |
| [README_CLI.md](README_CLI.md)             | CLI commands, format selection, extraction, and reports |
| [README_Core.md](README_Core.md)           | Python Core API and archive operations                  |
| [UI/V1/README.md](UI/V1/README.md)         | Desktop GUI installation and usage                      |
| [docs/format-spec.md](docs/format-spec.md) | Current DRP format observations                         |

## Development

Install the project in editable mode with development dependencies, then run:

```bash
python -m pip install -e ".[dev]"
pytest
ruff check .
```

## Research and limitations

- Format detection is signature-based. It does not fully parse or semantically validate every embedded file format.
- Each Entry supports at most four Subfiles in the currently implemented layout.
- The parser preserves raw global and Entry header bytes, but unknown fields are not fully interpreted.
- The parser checks Zlib stream completion and decompressed sizes. It does not verify an archive CRC or establish authenticity.
- Rebuilding recompresses Subfile contents; compressed bytes may therefore differ from the original even when decompressed contents are preserved.
- The writer refuses to overwrite an existing destination file.
- Treat original archives as read-only backups and verify rebuilt files independently.

## Unofficial software and game data

This is an independent research project. It is not affiliated with, endorsed by, or sponsored by Bandai Namco Entertainment or its affiliates.

The repository is intended for technical research and analysis of the DRP format. It does not include game assets or other game content; users must supply files they are entitled to use. The project does not encourage cheating or unfair online play.

## AI-assisted development

Some source code and documentation may have been created with AI assistance. Implementations and explanations may contain errors. Please report suspected defects or inaccuracies through GitHub Issues.

## Disclaimer

The software is provided "AS IS", without warranties of any kind. Use it at your own risk. The maintainers are not responsible for data loss, corrupted archives, software failures, console issues, or other damages arising from its use.

## License

No license has been specified. All rights not expressly granted remain reserved.
