import json
from types import SimpleNamespace
from drp_toolkit import workflow
import sys

import pytest

from drp_toolkit import cli


def test_list_without_archive(tmp_path, capsys, monkeypatch):
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["drp", "--formats-dir", str(tmp_path), "--list-formats"])
    cli.main()
    assert "a.json: Enabled" in capsys.readouterr().out


def test_selector():
    from drp_toolkit.selection import parse_selector
    assert parse_selector("12:3") == (12, 3)


def test_profile(tmp_path):
    p = tmp_path / "profile.json"
    p.write_text(json.dumps({"disable": ["a.json"]}), encoding="utf-8")
    assert cli.read_profile(p) == {"disable": ["a.json"]}
    p.write_text('{"disable": "bad"}', encoding="utf-8")
    with pytest.raises(ValueError):
        cli.read_profile(p)


def test_save_profile(tmp_path, monkeypatch):
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    profile = tmp_path / "profile.json"
    monkeypatch.setattr(sys, "argv", ["drp", "--formats-dir", str(tmp_path),
                                      "--list-formats", "--save-profile", str(profile)])
    cli.main()
    assert cli.read_profile(profile) == {"disable": [], "add": []}
    with pytest.raises(SystemExit):
        cli.main()

def test_extract_selection(tmp_path, monkeypatch):
    from drp_toolkit.structures import DRPSubfile
    import zlib
    data = b"sample"
    sub = DRPSubfile(decompressed_size=len(data), compressed_data=zlib.compress(data))
    class Archive:
        def get_subfile(self, entry, index):
            return sub
    item = SimpleNamespace(
	    entry_index=0,
	    subfile_index=0,
	    is_known=False,
	    format_name="Unknown",
	    extension=None,
	)
    report = SimpleNamespace(subfiles=[item])
    monkeypatch.setattr(cli, "print_report", lambda r: None)
    monkeypatch.setattr(cli.FormatRegistry, "load", lambda self, **kw: ())
    monkeypatch.setattr(workflow, "FormatDetector", lambda f: None)
    monkeypatch.setattr(workflow.DRPArchive, "from_file", lambda p: Archive())
    monkeypatch.setattr(
    workflow,
    "DRPScanner",
    lambda d: SimpleNamespace(scan=lambda a: report),
)
    monkeypatch.setattr(sys, "argv", ["drp", "input.drp", "--formats-dir", str(tmp_path),
                                     "--extract-unknown", "--no-json",
                                     "--output-dir", str(tmp_path / "out")])
    cli.main()
    assert (tmp_path / "out/0000_unnamed/subfile_00.bin").read_bytes() == data