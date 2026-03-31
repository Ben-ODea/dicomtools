"""Tests for dicomrecon.pentest.wordlists."""
from dicomrecon.pentest.wordlists import (
    VENDOR_AETS,
    FUZZ_LONG,
    FUZZ_SQLI,
    FUZZ_FORMAT,
    FUZZ_PATH,
    FUZZ_UNICODE,
    FUZZ_NULL,
    FUZZ_ALL,
)


# ── VENDOR_AETS ───────────────────────────────────────────────────────────────

def test_vendor_aets_is_list():
    assert isinstance(VENDOR_AETS, list)


def test_vendor_aets_non_empty():
    assert len(VENDOR_AETS) > 0


def test_vendor_aets_all_strings():
    for aet in VENDOR_AETS:
        assert isinstance(aet, str)


def test_vendor_aets_contains_common_names():
    aets_upper = [a.upper() for a in VENDOR_AETS]
    assert "ANY-SCP" in aets_upper
    assert "ORTHANC" in aets_upper
    assert "DCM4CHEE" in aets_upper


def test_vendor_aets_no_aet_exceeds_16_chars():
    """DICOM AE titles must be 0-16 characters."""
    for aet in VENDOR_AETS:
        assert len(aet) <= 16, f"AET too long: '{aet}'"


# ── FUZZ_LONG ─────────────────────────────────────────────────────────────────

def test_fuzz_long_is_list():
    assert isinstance(FUZZ_LONG, list)


def test_fuzz_long_non_empty():
    assert len(FUZZ_LONG) > 0


def test_fuzz_long_all_strings():
    for p in FUZZ_LONG:
        assert isinstance(p, str)


def test_fuzz_long_contains_boundary_values():
    lengths = {len(p) for p in FUZZ_LONG}
    # Should contain at least one entry >= 64 and one >= 65535
    assert any(n >= 64 for n in lengths)
    assert any(n >= 65535 for n in lengths)


# ── FUZZ_SQLI ─────────────────────────────────────────────────────────────────

def test_fuzz_sqli_is_list():
    assert isinstance(FUZZ_SQLI, list)


def test_fuzz_sqli_non_empty():
    assert len(FUZZ_SQLI) > 0


def test_fuzz_sqli_contains_classics():
    combined = "\n".join(FUZZ_SQLI)
    assert "OR" in combined
    assert "DROP" in combined or "UNION" in combined


# ── FUZZ_FORMAT ───────────────────────────────────────────────────────────────

def test_fuzz_format_is_list():
    assert isinstance(FUZZ_FORMAT, list)


def test_fuzz_format_non_empty():
    assert len(FUZZ_FORMAT) > 0


def test_fuzz_format_contains_percent_s():
    assert any("%s" in p for p in FUZZ_FORMAT)


# ── FUZZ_PATH ─────────────────────────────────────────────────────────────────

def test_fuzz_path_is_list():
    assert isinstance(FUZZ_PATH, list)


def test_fuzz_path_non_empty():
    assert len(FUZZ_PATH) > 0


def test_fuzz_path_contains_traversals():
    combined = "\n".join(FUZZ_PATH)
    assert "../" in combined or "..\\" in combined


def test_fuzz_path_contains_etc_passwd():
    assert any("etc/passwd" in p for p in FUZZ_PATH)


# ── FUZZ_UNICODE ──────────────────────────────────────────────────────────────

def test_fuzz_unicode_is_list():
    assert isinstance(FUZZ_UNICODE, list)


def test_fuzz_unicode_non_empty():
    assert len(FUZZ_UNICODE) > 0


def test_fuzz_unicode_all_strings():
    for p in FUZZ_UNICODE:
        assert isinstance(p, str)


def test_fuzz_unicode_contains_rtl():
    assert any("\u202e" in p for p in FUZZ_UNICODE)


# ── FUZZ_NULL ─────────────────────────────────────────────────────────────────

def test_fuzz_null_is_list():
    assert isinstance(FUZZ_NULL, list)


def test_fuzz_null_non_empty():
    assert len(FUZZ_NULL) > 0


def test_fuzz_null_all_bytes():
    for p in FUZZ_NULL:
        assert isinstance(p, bytes), f"Expected bytes, got {type(p)}"


def test_fuzz_null_contains_null_byte():
    assert any(b"\x00" in p for p in FUZZ_NULL)


# ── FUZZ_ALL ──────────────────────────────────────────────────────────────────

def test_fuzz_all_is_list():
    assert isinstance(FUZZ_ALL, list)


def test_fuzz_all_non_empty():
    assert len(FUZZ_ALL) > 0


def test_fuzz_all_all_strings():
    for p in FUZZ_ALL:
        assert isinstance(p, str)


def test_fuzz_all_is_union_of_string_lists():
    expected_len = len(FUZZ_LONG) + len(FUZZ_SQLI) + len(FUZZ_FORMAT) + len(FUZZ_PATH) + len(FUZZ_UNICODE)
    assert len(FUZZ_ALL) == expected_len


def test_fuzz_all_excludes_null_bytes():
    """FUZZ_ALL must only contain str, not bytes payloads."""
    assert FUZZ_NULL not in FUZZ_ALL  # FUZZ_NULL is bytes — must stay separate
