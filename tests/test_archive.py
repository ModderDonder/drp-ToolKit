
import pytest

from drp_toolkit.archive import DRPArchive
from drp_toolkit.exceptions import DRPFormatError
from drp_toolkit.structures import (
    DRPEntry,
    DRPHeader,
    DRPSubfile,
)
from drp_toolkit.subfile import build_subfile, serialize_subfile
from drp_toolkit.validation import validate_archive

def make_archive():
    data = b"original test data"

    subfile = build_subfile(data)

    entry = DRPEntry(
        name_raw=b"test_entry\x00",
        filetype_a=0,
        filetype_b=0,
        entry_size=0x60,
        unknown_48=0,
        subfile_count=1,
        padding_field=0,
        file_end_offsets=(0x10, 0, 0, 0),
        subfiles=[subfile],
        raw_header=bytes(0x60),
    )

    header = DRPHeader(
        raw=bytes(0x60),
        unknown_14=0,
        entry_count=1,
        randxs_seed=0,
    )

    return DRPArchive(header, [entry])

def test_get_entry():
    archive = make_archive()

    entry = archive.get_entry(0)

    assert isinstance(entry, DRPEntry)

def test_get_subfile():
    archive = make_archive()

    subfile = archive.get_subfile(0, 0)

    assert isinstance(subfile, DRPSubfile)

def test_get_subfile_data():
    archive = make_archive()

    data = archive.get_subfile_data(0, 0)

    assert data == b"original test data"

def test_replace_subfile():
    archive = make_archive()

    archive.replace_subfile(
        0,
        0,
        b"new test data",
    )

    result = archive.get_subfile_data(0, 0)

    assert result == b"new test data"

def test_replace_subfile_keeps_original_on_failure():
    archive = make_archive()

    original = archive.get_subfile(0, 0)

    with pytest.raises(TypeError):
        archive.replace_subfile(
            0,
            0,
            "this is not bytes",
        )

    assert archive.get_subfile(0, 0) is original

def test_invalid_entry_index():
    archive = make_archive()

    with pytest.raises(IndexError):
        archive.get_entry(1)

def test_invalid_subfile_index():
    archive = make_archive()

    with pytest.raises(IndexError):
        archive.get_subfile(0, 1)

def test_invalid_index_type():
    archive = make_archive()

    with pytest.raises(TypeError):
        archive.get_entry("0")

def test_from_bytes_invalid_data():
    with pytest.raises(DRPFormatError):
        DRPArchive.from_bytes(b"invalid")


def test_constructor_rejects_entry_count_mismatch():
    archive = make_archive()
    archive.header.entry_count = 2

    with pytest.raises(DRPFormatError, match="Entry count"):
        DRPArchive(archive.header, archive.entries)


def test_add_entry():
    archive = make_archive()
    entry = archive.get_entry(0)

    added = archive.add_entry(entry)

    assert len(archive.entries) == 2
    assert archive.header.entry_count == 2
    assert int.from_bytes(archive.header.raw[0x16:0x18], "big") == 2
    assert added is not entry

def test_add_entry_at_position():
    archive = make_archive()
    entry = archive.get_entry(0)

    archive.add_entry(entry, index=0)

    assert len(archive.entries) == 2
    assert archive.entries[0] is not entry

def test_add_entry_invalid_index():
    archive = make_archive()
    entry = archive.get_entry(0)

    with pytest.raises(IndexError):
        archive.add_entry(entry, index=2)

def test_remove_entry():
    archive = make_archive()

    removed = archive.remove_entry(0)

    assert isinstance(removed, DRPEntry)
    assert len(archive.entries) == 0
    assert archive.header.entry_count == 0

def test_remove_entry_invalid_index():
    archive = make_archive()

    with pytest.raises(IndexError):
        archive.remove_entry(1)

def test_move_entry():
    archive = make_archive()

    second = archive.add_entry(archive.get_entry(0))
    third = archive.add_entry(archive.get_entry(0))

    archive.move_entry(2, 0)

    assert archive.entries[0] is third
    assert archive.entries[1] is archive.entries[1]
    assert archive.header.entry_count == 3

def test_replace_entry():
    archive = make_archive()
    original = archive.get_entry(0)

    replacement = archive.replace_entry(0, original)

    assert archive.entries[0] is replacement
    assert replacement is not original
    assert archive.header.entry_count == 1

def test_replace_entry_invalid_type():
    archive = make_archive()

    with pytest.raises(TypeError):
        archive.replace_entry(0, b"invalid")
def test_add_subfile():
    archive = make_archive()

    original_count = archive.get_entry(0).subfile_count

    new_subfile = archive.add_subfile(0, b"new subfile data")

    assert archive.get_entry(0).subfile_count == original_count + 1
    assert archive.get_subfile_data(
        0, original_count
    ) == b"new subfile data"
    assert new_subfile is archive.get_subfile(0, original_count)


def test_add_subfile_at_position():
    archive = make_archive()

    original_first = archive.get_subfile(0, 0)

    archive.add_subfile(0, b"inserted data", index=0)

    assert archive.get_subfile_data(0, 0) == b"inserted data"
    assert archive.get_subfile(0, 1) is original_first


def test_add_subfile_invalid_index():
    archive = make_archive()

    with pytest.raises(IndexError):
        archive.add_subfile(0, b"data", index=999)


def test_add_fifth_subfile():
    archive = make_archive()
    entry = archive.get_entry(0)

    while entry.subfile_count < 4:
        archive.add_subfile(0, b"extra data")

    with pytest.raises(DRPFormatError):
        archive.add_subfile(0, b"fifth subfile")


def test_remove_subfile():
    archive = make_archive()

    original_count = archive.get_entry(0).subfile_count
    removed = archive.remove_subfile(0, 0)

    assert isinstance(removed, DRPSubfile)
    assert archive.get_entry(0).subfile_count == original_count - 1


def test_remove_subfile_invalid_index():
    archive = make_archive()

    with pytest.raises(IndexError):
        archive.remove_subfile(0, 999)


def test_move_subfile():
    archive = make_archive()

    # 移動テスト用に2個目のSubfileを追加
    archive.add_subfile(0, b"second subfile data")

    first = archive.get_subfile(0, 0)
    second = archive.get_subfile(0, 1)

    archive.move_subfile(0, 0, 1)

    assert archive.get_subfile(0, 0) is second
    assert archive.get_subfile(0, 1) is first
    assert archive.get_entry(0).subfile_count == 2



def test_rebuild_after_subfile_edits():
    archive = make_archive()

    # Subfileを追加
    archive.add_subfile(0, b"second subfile")

    # もう1つ追加
    archive.add_subfile(0, b"third subfile")

    # 順番を変更
    archive.move_subfile(0, 0, 2)

    # 1つ削除
    archive.remove_subfile(0, 1)

    # DRPデータに再構築
    rebuilt_data = archive.to_bytes()

    # 再読み込み
    loaded = DRPArchive.from_bytes(rebuilt_data)

    # Entry数を確認
    assert len(loaded.entries) == 1

    # Subfile数を確認
    assert loaded.get_entry(0).subfile_count == 2

    # Subfileの内容を確認
    assert loaded.get_subfile_data(0, 0) == b"second subfile"
    assert loaded.get_subfile_data(0, 1) == b"original test data"


def test_rebuild_after_entry_edits():
    archive = make_archive()

    # Entryを追加
    archive.add_entry(archive.get_entry(0))

    # 2番目のEntryのSubfileを変更
    archive.replace_subfile(1, 0, b"second entry data")

    # さらにEntryを追加
    archive.add_entry(archive.get_entry(0))

    # 3番目のEntryのSubfileを変更
    archive.replace_subfile(2, 0, b"third entry data")

    # Entryの順番を変更
    archive.move_entry(2, 0)

    # 真ん中のEntryを削除
    archive.remove_entry(1)

    # DRPデータに再構築
    rebuilt_data = archive.to_bytes()

    # 再読み込み
    loaded = DRPArchive.from_bytes(rebuilt_data)

    # Entry数を確認
    assert len(loaded.entries) == 2
    assert loaded.header.entry_count == 2

    # Entryの順番とデータを確認
    assert loaded.get_subfile_data(0, 0) == b"third entry data"
    assert loaded.get_subfile_data(1, 0) == b"second entry data"


@pytest.mark.parametrize("compression_level", [0, 1, 6, 9])
def test_to_bytes_with_compression_levels(compression_level):
    """指定した圧縮レベルで再構築してもSubfileの内容が保持される。"""
    archive = make_archive()
    archive.add_subfile(0, b"second subfile data")
    archive.add_entry(archive.get_entry(0))
    archive.replace_subfile(1, 0, b"second entry data")

    expected_data = [
        [
            archive.get_subfile_data(entry_index, subfile_index)
            for subfile_index in range(entry.subfile_count)
        ]
        for entry_index, entry in enumerate(archive.entries)
    ]

    rebuilt_data = archive.to_bytes(compression_level=compression_level)
    loaded = DRPArchive.from_bytes(rebuilt_data)

    actual_data = [
        [
            loaded.get_subfile_data(entry_index, subfile_index)
            for subfile_index in range(entry.subfile_count)
        ]
        for entry_index, entry in enumerate(loaded.entries)
    ]

    assert actual_data == expected_data


@pytest.mark.parametrize("compression_level", [0, 1, 6, 9])
def test_save_with_compression_levels(tmp_path, compression_level):
    """save()でも指定した圧縮レベルで正常に保存・再読み込みできる。"""
    archive = make_archive()
    archive.add_subfile(0, b"second subfile data")

    expected_data = [
        archive.get_subfile_data(0, subfile_index)
        for subfile_index in range(archive.get_entry(0).subfile_count)
    ]

    output_path = tmp_path / f"archive_level_{compression_level}.drp"
    saved_path = archive.save(output_path, compression_level=compression_level)

    assert saved_path == output_path
    assert output_path.exists()

    loaded = DRPArchive.from_file(output_path)
    actual_data = [
        loaded.get_subfile_data(0, subfile_index)
        for subfile_index in range(loaded.get_entry(0).subfile_count)
    ]

    assert actual_data == expected_data



def test_subfile_edits_keep_entry_metadata_in_sync():
    archive = make_archive()
    entry = archive.get_entry(0)

    archive.add_subfile(0, b"second subfile")
    archive.move_subfile(0, 0, 1)
    archive.replace_subfile(0, 0, b"replacement subfile")
    archive.remove_subfile(0, 1)

    expected_offset = len(serialize_subfile(entry.subfiles[0]))
    assert entry.subfile_count == 1
    assert entry.file_end_offsets == (expected_offset, 0, 0, 0)
    assert entry.entry_size == 0x60 + expected_offset
    assert int.from_bytes(entry.raw_header[0x44:0x48], "big") == entry.entry_size
    assert int.from_bytes(entry.raw_header[0x4A:0x4C], "big") == 1
    assert int.from_bytes(entry.raw_header[0x50:0x54], "big") == expected_offset
    assert entry.raw_header[0x54:0x60] == bytes(12)

    report = validate_archive(archive.header, archive.entries)
    assert report.is_valid
