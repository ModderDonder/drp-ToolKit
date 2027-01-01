# drp-Toolkit CLI

The `drp` command-line interface scans DRP archives, detects embedded Subfile formats, writes JSON scan reports, and extracts selected Subfiles. It uses the drp-Toolkit Core library; see [README_Core.md](README_Core.md) for the Python API.

## Requirements and installation

- Python 3.10 or later
- No third-party runtime dependencies

From the repository root:

```bash
python -m pip install .
```

For editable development installation:

```bash
python -m pip install -e ".[dev]"
```

This installs the `drp` console command.

## Usage

```text
drp [ARCHIVE] [OPTIONS]
```

An archive path is required unless `--list-formats` is used. Format listing can be combined with a scan.

## Basic examples

Scan an archive:

```bash
drp path/to/archive.drp
```

List available format definitions:

```bash
drp --list-formats
```

Extract Entry 2, Subfile 0 (indices are zero-based):

```bash
drp archive.drp --extract 2:0
```

Extract every Subfile that was not recognized:

```bash
drp archive.drp --extract-unknown
```

Extract all Subfiles detected as PNG:

```bash
drp archive.drp --filter-format PNG
```

Combine selection methods and choose an output directory:

```bash
drp archive.drp --extract 2:0 --extract-unknown --all-bin --output-dir output
```

## Options

### Archive and format definitions

| Argument | Description |
| --- | --- |
| `ARCHIVE` | Input DRP archive. Optional only with `--list-formats`. |
| `--formats-dir DIR` | Directory containing registered JSON definitions. Defaults to `formats` relative to the current working directory. |
| `--list-formats` | List discovered definitions and whether each is enabled. May be used with a scan. |
| `--disable-format FILE` | Disable a registered definition file. Repeatable. |
| `--add-format FILE` | Add an additional definition file. Repeatable; external files are supported. |
| `--only-format FILE` | Use only the specified definition files. Repeatable. Cannot be combined with `--disable-format` or `--add-format`. |
| `--profile FILE` | Read format selection from a JSON profile. Cannot be combined with the direct format-selection options. |
| `--save-profile FILE` | Save the current format selection to a new JSON profile. Existing files are not overwritten. |

A filename without a directory component is resolved relative to `--formats-dir`. A path that includes a directory component is resolved as supplied.

### JSON report

| Option | Description |
| --- | --- |
| `--json OUTPUT` | Write the report to the specified path. |
| `--no-json` | Disable JSON report output. |

The options are mutually exclusive. By default, the report is written beside the input archive as `<archive-stem>_result.json`.

The CLI protects the input archive, selected and registered format files, and profile files from being overwritten by the report output. Extraction also checks its target paths against protected inputs and report paths.

### Extraction

| Option | Description |
| --- | --- |
| `--extract ENTRY:SUBFILE` | Extract a specific Subfile using zero-based indices. Repeatable. |
| `--extract-unknown` | Extract all Subfiles not recognized by the active definitions. |
| `--filter-format NAME` | Extract Subfiles whose detected format name matches NAME, case-insensitively. Repeatable. |
| `--all-bin` | Use the `.bin` extension for every extracted file. |
| `--output-dir DIR` | Extraction destination. Defaults to `extracted`. |

When multiple selection options are supplied, the CLI extracts the union of all selected Subfiles. Explicit selectors are validated against the scan results.

Each Entry is written to its own directory. Output filenames include the Subfile index and detected extension; unknown formats use `.bin`. Existing output filenames are not overwritten: a numbered alternative is chosen. An `extraction_metadata.json` file records the source archive and extracted-file metadata. If that metadata filename already exists, a new unused name is chosen.

## Format-definition JSON

Definition files are UTF-8 JSON documents. The root must be an object with integer `version: 1` and a `formats` array.

Example:

```json
{
  "version": 1,
  "formats": [
    {
      "name": "Example Format",
      "extension": ".dat",
      "category": "example",
      "signatures": [
        {
          "offset": 0,
          "bytes": "44 41 54 41"
        }
      ],
      "confidence": "high",
      "priority": 100,
      "descriptions": {
        "en": "An example binary format.",
        "ja": "形式定義の例です。"
      },
      "references": [],
      "notes": ""
    }
  ]
}
```

### Fields

| Field | Required | Description |
| --- | --- | --- |
| `version` | Yes | Must be the integer `1`. |
| `formats` | Yes | Array of format-definition objects. |
| `name` | Yes | Non-empty format name. Names must be unique across all loaded files, ignoring case. |
| `extension` | Yes | Non-empty extension beginning with a dot, such as `.dat`. |
| `category` | No | Category label; defaults to `unknown`. |
| `signatures` | Yes | Non-empty array of byte signatures. |
| `signatures[].offset` | Yes | Non-negative integer byte offset. |
| `signatures[].bytes` | Yes | Non-empty hexadecimal byte string. Spaces are accepted by Python's hexadecimal decoder. |
| `confidence` | No | `high`, `medium`, or `low`; defaults to `medium`. |
| `priority` | No | Integer priority; defaults to `100`. |
| `descriptions` | No | Object mapping language codes to strings. |
| `references` | No | Array of strings. |
| `notes` | No | String; defaults to an empty string. |

A definition matches only when **all** of its signatures match at their exact byte offsets. Wildcards and masks are not supported by the current loader. Higher-priority definitions are intended to take precedence in detection; consult the detector implementation when relying on tie behavior.

## Format-selection examples

Disable a registered definition:

```bash
drp archive.drp --disable-format experimental.json
```

Add an external definition:

```bash
drp archive.drp --add-format custom/formats/custom.json
```

Use only two definition files:

```bash
drp archive.drp --only-format default.json --only-format custom.json
```

List enabled/disabled states while scanning:

```bash
drp archive.drp --list-formats
```

## Selection profiles

A profile is a JSON object with one or more of the keys `disable`, `add`, and `only`. Each supplied value must be an array of non-empty strings. The same file-resolution rules as the corresponding CLI options apply.

Example:

```json
{
  "disable": ["experimental.json"],
  "add": ["custom/custom-format.json"]
}
```

Load a profile:

```bash
drp archive.drp --profile selection.json
```

Save the current selection to a new profile:

```bash
drp --list-formats --save-profile selection.json
```

Saving uses exclusive file creation and will not overwrite an existing file. A profile cannot be combined with `--disable-format`, `--add-format`, or `--only-format`.

## JSON scan report

The report has two top-level properties:

- `summary`: Entry and Subfile totals, known and unknown counts, and counts grouped by detected format name.
- `subfiles`: One object for each scanned Subfile.

Each Subfile object contains:

| Property | Description |
| --- | --- |
| `entry_index` | Zero-based Entry index. |
| `subfile_index` | Zero-based Subfile index. |
| `entry_name` | Decoded Entry name. |
| `compressed_size` | Size of the compressed Zlib stream, excluding the size field and padding. |
| `decompressed_size` | Size of the decompressed data. |
| `format_name` | Detected format name, or `Unknown`. |
| `extension` | Detected extension, or `.bin` when unknown. |
| `confidence` | Definition confidence, or `none` when unknown. |
| `is_known` | Whether a definition matched. |
| `first_bytes` | Up to the first 16 decompressed bytes as space-separated hexadecimal. |

## Errors and exit behavior

The CLI reports caught filesystem and value errors as command errors and exits with status 1. Argument-parser errors use argparse's standard handling.

Common causes include:

- Missing archive path when neither scanning nor listing-only usage is valid.
- Extraction requested without an archive.
- A selector that does not match `ENTRY:SUBFILE` or refers to a missing Subfile.
- A profile combined with direct format-selection options.
- Missing or invalid JSON definition/profile files.
- An output path that conflicts with a protected input or report path.

## Limitations

- Detection compares configured byte signatures; it does not prove the complete structure or validity of an embedded format.
- Unknown Subfiles can be reported and extracted as `.bin`.
- DRP header fields and CRC behavior remain partly unexplored.
- A successful scan or extraction does not establish compatibility with every DRP variant.

For the lower-level API and archive-editing operations, see [README_Core.md](README_Core.md). For current format observations, see [docs/format-spec.md](docs/format-spec.md).
