"""Command-line entry point for drp-Toolkit."""

import argparse
from pathlib import Path

from drp_toolkit.profiles import read_profile, save_profile
from drp_toolkit.selection import extract_selected
from drp_toolkit.workflow import scan_archive
from drp_toolkit.reporting import report_to_dict, save_report_json

from drp_toolkit.archive import DRPArchive
from drp_toolkit.detection import FormatDetector
from drp_toolkit.detection.registry import FormatRegistry
from drp_toolkit.scanner import DRPScanner, ScanReport


def print_report(report: ScanReport) -> None:
    """Display a scan report."""

    print("\n=== Archive Summary ===")
    print(f"Entries     : {report.entry_count}")
    print(f"Subfiles    : {report.subfile_count}")
    print(f"Known       : {report.known_count}")
    print(f"Unknown     : {report.unknown_count}")

    print("\n=== Format Counts ===")

    for name, count in sorted(report.format_counts.items()):
        print(f"{name}: {count}")

    print("\n=== Unknown Subfiles ===")

    if report.unknown_count == 0:
        print("No unknown subfiles.")
        return

    for item in report.subfiles:
        if item.is_known:
            continue

        print(
            f"\nEntry {item.entry_index}, "
            f"Subfile {item.subfile_index}"
        )
        print(f"  Name         : {item.entry_name}")
        print(f"  Compressed   : {item.compressed_size} bytes")
        print(f"  Decompressed : {item.decompressed_size} bytes")
        print(f"  First bytes  : {item.first_bytes.hex(' ')}")


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""

    parser = argparse.ArgumentParser(
        description="Scan formats inside a DRP archive."
    )

    parser.add_argument(
        "archive",
        nargs="?",
        type=Path,
        help="Path to the DRP archive",
    )

    parser.add_argument(
        "--formats-dir",
        type=Path,
        default=Path("formats"),
        help="Directory containing format definition JSON files",
    )

    parser.add_argument(
        "--disable-format",
        action="append",
        default=[],
        metavar="FILE",
        help="Disable a format definition JSON (repeatable)",
    )

    parser.add_argument(
        "--add-format",
        action="append",
        default=[],
        metavar="FILE",
        help="Add a format definition JSON (repeatable)",
    )

    parser.add_argument(
        "--only-format",
        action="append",
        default=None,
        metavar="FILE",
        help="Use only specified format definition JSON files",
    )

    parser.add_argument("--list-formats", action="store_true")
    parser.add_argument("--extract", action="append", default=[], metavar="ENTRY:SUBFILE")
    parser.add_argument("--extract-unknown", action="store_true")
    parser.add_argument("--filter-format", action="append", default=[], metavar="NAME")
    parser.add_argument("--all-bin", action="store_true", help="Save all extracted files with .bin extension")
    parser.add_argument("--output-dir", type=Path, default=Path("extracted"))
    parser.add_argument("--profile", type=Path, help="Load format selection from a JSON profile")
    parser.add_argument("--save-profile", type=Path, help="Save format selection to a new JSON file")

    output_options = parser.add_mutually_exclusive_group()

    output_options.add_argument(
        "--json",
        type=Path,
        metavar="OUTPUT",
        help="Specify a custom JSON output path",
    )

    output_options.add_argument(
        "--no-json",
        action="store_true",
        help="Disable JSON output",
    )

    return parser


def main() -> None:
    """Run the DRP format scanner."""
    parser = build_parser()
    args = parser.parse_args()
    if args.archive is None and not args.list_formats:
        parser.error("archive is required unless --list-formats is used")
    if args.archive is None and (args.extract or args.extract_unknown or args.filter_format):
        parser.error("Extraction requires an archive")
    try:
        selection = {"disable": args.disable_format, "add": args.add_format,
                     "only": args.only_format}
        if args.profile:
            if args.disable_format or args.add_format or args.only_format is not None:
                parser.error("--profile cannot be combined with format selection options")
            profile = read_profile(args.profile)
            selection = {"disable": profile.get("disable", []),
                         "add": profile.get("add", []), "only": profile.get("only")}
        registry = FormatRegistry(args.formats_dir)
        selected = registry.select_files(**selection)
        if args.list_formats:
            print("=== Format Definitions ===")
            for path in registry.list_files():
                print(f"{path.name}: {'Enabled' if path.resolve() in selected else 'Disabled'}")
            for path in selected:
                if path.parent != args.formats_dir.resolve():
                    print(f"{path}: Enabled (external)")
        if args.save_profile:
            if args.profile and args.save_profile.resolve() == args.profile.resolve():
                parser.error("Cannot overwrite input profile")
            save_profile(args.save_profile, selection)
            print(f"Profile saved: {args.save_profile}")
        if args.archive is None:
            return
        output_path = args.json or args.archive.with_name(f"{args.archive.stem}_result.json")
        if not args.no_json:
            protected = {args.archive.resolve(), *(p.resolve() for p in selected),
                         *(p.resolve() for p in registry.list_files())}
            if args.profile:
                protected.add(args.profile.resolve())
            if args.save_profile:
                protected.add(args.save_profile.resolve())
            if output_path.resolve() in protected:
                parser.error("JSON output must differ from input and definition paths")
        archive, report = scan_archive(args.archive, registry, selection)
        print_report(report)
        if not args.no_json:
            save_report_json(report, output_path)
            print(f"\nJSON saved: {output_path}")
        if args.extract or args.extract_unknown or args.filter_format:
            protected = {output_path.resolve(), *(p.resolve() for p in selected),
                         *(p.resolve() for p in registry.list_files())}
            if args.profile:
                protected.add(args.profile.resolve())
            if args.save_profile:
                protected.add(args.save_profile.resolve())
            paths, metadata_path = extract_selected(
                archive, report, archive_path=args.archive, output_dir=args.output_dir,
                selectors=args.extract, extract_unknown=args.extract_unknown,
                filter_format=args.filter_format, all_bin=args.all_bin,
                protected=protected,
            )
            for path in paths:
                print(f"Extracted: {path}")
            print(f"Extraction metadata saved: {metadata_path}")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
