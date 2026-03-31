"""Tests for dicomtools.target — parse_target() and DicomTarget."""
import pytest
from dicomtools.target import (
    parse_target,
    DicomTarget,
    DEFAULT_PORT,
    DEFAULT_CALLED_AET,
    DEFAULT_CALLING_AET,
)


# ── happy path ────────────────────────────────────────────────────────────────

def test_host_only():
    t = parse_target("192.168.1.10")
    assert t.host == "192.168.1.10"
    assert t.port == DEFAULT_PORT
    assert t.called_aet == DEFAULT_CALLED_AET
    assert t.calling_aet == DEFAULT_CALLING_AET


def test_host_and_port():
    t = parse_target("192.168.1.10:11112")
    assert t.host == "192.168.1.10"
    assert t.port == 11112


def test_called_aet_and_host():
    t = parse_target("PACS01@192.168.1.10")
    assert t.called_aet == "PACS01"
    assert t.host == "192.168.1.10"
    assert t.port == DEFAULT_PORT


def test_full_format():
    t = parse_target("PACS01@192.168.1.10:104")
    assert t.called_aet == "PACS01"
    assert t.host == "192.168.1.10"
    assert t.port == 104


def test_hostname():
    t = parse_target("my-pacs.hospital.org:11112")
    assert t.host == "my-pacs.hospital.org"
    assert t.port == 11112


def test_localhost():
    t = parse_target("localhost:4242")
    assert t.host == "localhost"
    assert t.port == 4242


def test_called_aet_uppercased():
    t = parse_target("pacs01@192.168.1.1")
    assert t.called_aet == "PACS01"


def test_calling_aet_uppercased():
    t = parse_target("192.168.1.1", calling_aet="myclient")
    assert t.calling_aet == "MYCLIENT"


def test_custom_calling_aet():
    t = parse_target("192.168.1.1:104", calling_aet="TESTCALLER")
    assert t.calling_aet == "TESTCALLER"


def test_str_representation():
    t = parse_target("PACS@10.0.0.1:104", calling_aet="SCU")
    s = str(t)
    assert "PACS" in s
    assert "10.0.0.1" in s
    assert "104" in s
    assert "SCU" in s


def test_dicomtarget_dataclass():
    t = DicomTarget(host="10.0.0.1", port=104, called_aet="PACS", calling_aet="SCU")
    assert t.host == "10.0.0.1"
    assert t.port == 104


# ── port validation ───────────────────────────────────────────────────────────

def test_port_zero_invalid():
    with pytest.raises(ValueError):
        parse_target("192.168.1.1:0")


def test_port_max_valid():
    t = parse_target("192.168.1.1:65535")
    assert t.port == 65535


def test_port_overflow():
    """Ports > 65535 must be rejected."""
    with pytest.raises(ValueError):
        parse_target("192.168.1.1:99999")


# ── error cases ───────────────────────────────────────────────────────────────

def test_empty_string_raises():
    with pytest.raises(ValueError):
        parse_target("")


def test_whitespace_only_raises():
    with pytest.raises(ValueError):
        parse_target("   ")


def test_invalid_format_raises():
    with pytest.raises(ValueError):
        parse_target("not@valid@host")


def test_special_chars_in_host_raises():
    with pytest.raises(ValueError):
        parse_target("host with spaces")
