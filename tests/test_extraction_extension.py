from drp_toolkit.selection import extraction_extension
import pytest


def test_detected_extension():
    assert extraction_extension('.nut') == '.nut'
    assert extraction_extension('.bin') == '.bin'
    assert extraction_extension('') == '.bin'
    assert extraction_extension('.nut', True) == '.bin'


def test_invalid_extension():
    with pytest.raises(ValueError):
        extraction_extension('../bad')
