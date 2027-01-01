# DRP format notes

This document separates measured facts from hypotheses and unknowns.

## Confirmed in the inspected sample set

- Global header size: `0x60` bytes.
- Entry header size: `0x60` bytes.
- Entry records begin at file offset `0x60`.
- Each subfile segment begins with a 4-byte big-endian decompressed-size field.
- Compressed payloads are Zlib streams.
- Subfile end offsets are cumulative relative to the subfile-data region.
- Observed end offsets are aligned to `0x10`.
- Entry size follows `0x60 + final subfile end offset` in the inspected samples.

## Unknown / not established

- CRC algorithm and covered byte range.
- Meanings of unknown global-header fields.
- Meanings of Entry fields at offsets `0x48` and `0x4C`.
- Semantics of Filetype A and Filetype B.
- Exact padding byte-generation rules.
- Rules for unused end-offset slots.
- Filename encoding and maximum-length behavior.
- Whether all DRP variants use this same layout.

## Evidence policy

Do not promote a hypothesis to confirmed status without reproducible evidence.
Preserve unknown fields and raw header bytes during parsing and editing.
