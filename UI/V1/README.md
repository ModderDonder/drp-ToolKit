# drp-Toolkit Desktop GUI (V1)

V1 is the optional PySide6 desktop application for working with DRP archives. It uses the Python Core package in `src/drp_toolkit/`; it is not a separate archive implementation.

## Requirements and launch

- Python 3.10 or later
- PySide6 6.7 or later, below 7
- The Core package source in this repository

From the repository root, install the GUI dependency and launch the application:

```bash
python -m pip install -r UI/V1/requirements.txt
python UI/V1/main.py
```

The launcher adds the repository's `src` directory to the Python import path, so a separate installation of the Core package is not required when launching from this checkout. The CLI/Core installation instructions are in the [project overview](../../README.md).

## Workspace

The main window is organized around an archive tree and tabbed inspection views.

- **Archive Explorer:** browse Entries and their Subfiles, filter the tree, and select one or more nodes.
- **Analysis:** view filetype distribution and per-Entry size statistics.
- **Scan:** inspect detected format, extension, confidence, compressed/decompressed/stored sizes, and the first 16 bytes for each Subfile. The table supports filtering and filtered extraction.
- **Validation:** view structural and Zlib validation results.
- **Hex view / inspector:** inspect selected archive data in a hexadecimal and ASCII representation.

Opening an archive loads it, scans its Subfiles using the currently selected format definitions, and validates its structure. Scan and load work is dispatched through Qt's global thread pool; errors are displayed in a dialog.

## Editing Entries and Subfiles

The toolbar and archive-tree context actions provide archive editing operations, including adding, replacing, removing, and moving Entries or Subfiles.

V1 supports two sources when adding or replacing an Entry:

1. Select an Entry from another DRP archive.
2. Pack one to four ordinary files into a single Entry.

A single file becomes one Subfile. Multiple selected files become separate Subfiles in the same Entry. The Core format implementation currently supports at most four Subfiles per Entry. Imported file payloads are compressed with a selectable Zlib level.

Edits are tracked against the loaded archive. Entry and Subfile tree labels show change markers. **Undo** and **Redo** are available with Ctrl+Z and Ctrl+Y; the history keeps up to 100 edit states. **Discard / Reload** reopens the original file and discards the in-memory edits.

## Scanning, definitions, and profiles

The application scans using the JSON signature definitions in the repository's `formats/` directory. Use **Tools → Format Manager** to enable or disable registered definitions, or copy an external JSON definition into the formats directory. The copied definition is not automatically enabled; reopen the manager to select it.

Use **Tools → Load Profile** and **Tools → Save Profile As** to load or save format-selection profiles. Profiles use the same `disable`, `add`, and `only` keys as the CLI. See [README_CLI.md](../../README_CLI.md) for the JSON schema and selection semantics.

The scan is signature-based. A match does not establish that the complete embedded file is structurally valid.

## Extraction

The Extract workflow can export:

- Selected Subfiles (including all Subfiles under selected Entries)
- All Subfiles under selected Entries
- The entire archive
- Unknown formats only

The scan table also provides extraction of the currently visible/filtered results. Extracted files are placed in Entry-specific folders and use the detected extension, or `.bin` for unknown formats. The dialog can force `.bin` for every output and can remove the generated `extraction_metadata.json` after extraction.

## Export and recompression

V1's **Export Wizard** offers three recompression scopes:

- **All Subfiles:** decompress and recompress every Subfile.
- **Changed / New Subfiles:** recompress Subfiles that differ from the loaded baseline; unchanged Subfiles retain their existing compressed streams.
- **Selected Subfiles:** recompress only Subfiles under the currently selected Entry/Subfile nodes; other streams are retained.

The wizard accepts Zlib levels 0–9 and can validate the archive before export. It writes through a temporary file and then replaces the chosen destination. Existing destinations require confirmation. The completion dialog reports expanded payload size, compressed payload size, and their ratio.

This selective export behavior is specific to the V1 GUI export path. The Core API's `DRPArchive.to_bytes()` and `DRPArchive.save()` rebuild and recompress all Subfiles.

## Tools and localization

**Tools → Compression / Subfile Lab** provides operations for Zlib compression, Zlib decompression, building and serializing a DRP Subfile, and checking compressed bytes against original data. Inputs can be interpreted as UTF-8 text or hexadecimal bytes.

The **Language** menu lists the language catalogs found under `ui_v1/translations/` (plus English). The selected language is stored in `QSettings` and takes effect after restarting the application. English source strings are the fallback when a translation is missing; the checked-in `en.json` is currently an empty override catalog. Japanese translations are in `ja.json`. Some dynamically generated diagnostic text and Core exceptions may remain in English.

To add a language, add a JSON catalog whose keys are the original English source strings and whose values are translations, then add its display name to `_LANGUAGE_NAMES` in `ui_v1/i18n.py`.

## Limitations

- The Core parser currently supports at most four Subfiles per Entry.
- The format detector checks configured byte signatures; it does not deeply validate every detected format.
- Unknown DRP header fields and CRC behavior remain incompletely understood.
- There is no drag-and-drop workflow or cooperative cancellation of an active scan.
- GUI startup, interaction, and export behavior should be tested on the target operating system and sample archives before release.

## Related documentation

- [Project overview](../../README.md)
- [CLI reference](../../README_CLI.md)
- [Core API reference](../../README_Core.md)
- [DRP format research notes](../../docs/format-spec.md)
