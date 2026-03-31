"""Tests for dicomtools.version."""
import re
from dicomtools.version import VERSION, BANNER, AUTHOR
from dicomtools import __version__


def test_version_is_string():
    assert isinstance(VERSION, str)
    assert len(VERSION) > 0


def test_version_semver_format():
    assert re.match(r"^\d+\.\d+\.\d+", VERSION), f"VERSION '{VERSION}' not semver-like"


def test_package_version_matches():
    assert __version__ == VERSION


def test_banner_is_string():
    assert isinstance(BANNER, str)
    assert len(BANNER) > 0


def test_banner_contains_version():
    assert VERSION in BANNER


def test_banner_contains_project_name():
    assert "DICOM" in BANNER.upper()


def test_author_is_string():
    assert isinstance(AUTHOR, str)
    assert len(AUTHOR) > 0
