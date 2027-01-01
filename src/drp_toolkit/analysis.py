
"""Analysis utilities for DRP archives."""

from collections import Counter


def summarize_filetypes(entries):
    """Count entries grouped by FiletypeA and FiletypeB."""

    type_a_counts = Counter(
        entry.filetype_a for entry in entries
    )
    type_b_counts = Counter(
        entry.filetype_b for entry in entries
    )

    return {
        "entry_count": len(entries),
        "filetype_a": dict(sorted(type_a_counts.items())),
        "filetype_b": dict(sorted(type_b_counts.items())),
    }


def summarize_subfiles(entries):
    """Summarize compressed and decompressed Subfile sizes."""

    entry_results = []

    total_compressed = 0
    total_decompressed = 0
    total_stored = 0
    total_subfiles = 0

    for index, entry in enumerate(entries):
        name = (
            entry.name_raw
            .split(b"\x00", 1)[0]
            .decode("ascii", errors="replace")
        )

        compressed_size = 0
        decompressed_size = 0
        stored_size = 0

        for subfile in entry.subfiles:
            compressed_size += len(subfile.compressed_data)
            decompressed_size += subfile.decompressed_size
            stored_size += len(subfile.raw_data)

        total_compressed += compressed_size
        total_decompressed += decompressed_size
        total_stored += stored_size
        total_subfiles += len(entry.subfiles)

        if decompressed_size:
            compression_ratio = (
                compressed_size / decompressed_size * 100
            )
        else:
            compression_ratio = 0.0

        entry_results.append({
            "index": index,
            "name": name,
            "subfile_count": len(entry.subfiles),
            "compressed_size": compressed_size,
            "decompressed_size": decompressed_size,
            "stored_size": stored_size,
            "compression_ratio": compression_ratio,
        })

    if total_decompressed:
        total_ratio = total_compressed / total_decompressed * 100
    else:
        total_ratio = 0.0

    return {
        "entry_count": len(entries),
        "subfile_count": total_subfiles,
        "total_compressed_size": total_compressed,
        "total_decompressed_size": total_decompressed,
        "total_stored_size": total_stored,
        "compression_ratio": total_ratio,
        "entries": entry_results,
    }


def analyze_subfiles(entries):
    """Return detailed statistics for every Subfile."""

    results = []

    for entry_index, entry in enumerate(entries):
        name = (
            entry.name_raw
            .split(b"\x00", 1)[0]
            .decode("ascii", errors="replace")
        )

        for subfile_index, subfile in enumerate(entry.subfiles):
            compressed_size = len(subfile.compressed_data)
            decompressed_size = subfile.decompressed_size
            stored_size = len(subfile.raw_data)

            if decompressed_size:
                compression_ratio = (
                    compressed_size / decompressed_size * 100
                )
            else:
                compression_ratio = 0.0

            results.append({
                "entry_index": entry_index,
                "entry_name": name,
                "subfile_index": subfile_index,
                "compressed_size": compressed_size,
                "decompressed_size": decompressed_size,
                "stored_size": stored_size,
                "compression_ratio": compression_ratio,
            })

    return results
