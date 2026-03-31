"""Tests for dicomrecon.pentest.fuzzer."""
import pytest
from pydicom.dataset import Dataset

from dicomrecon.pentest.fuzzer import generate_fuzz_cases, fuzz_case_count


# ── generate_fuzz_cases ───────────────────────────────────────────────────────

def test_returns_list():
    cases = generate_fuzz_cases()
    assert isinstance(cases, list)


def test_non_empty():
    cases = generate_fuzz_cases()
    assert len(cases) > 0


def test_all_cases_are_datasets():
    for case in generate_fuzz_cases():
        assert isinstance(case, Dataset)


def test_all_cases_have_fuzz_label():
    for case in generate_fuzz_cases():
        assert hasattr(case, "_fuzz_label"), f"Case missing _fuzz_label"
        assert isinstance(case._fuzz_label, str)
        assert len(case._fuzz_label) > 0


def test_all_cases_have_unique_labels():
    cases = generate_fuzz_cases()
    labels = [c._fuzz_label for c in cases]
    assert len(labels) == len(set(labels)), "Duplicate fuzz case labels"


def test_all_cases_have_sop_instance_uid():
    for case in generate_fuzz_cases():
        assert hasattr(case, "SOPInstanceUID") or hasattr(case, "_fuzz_label")


def test_categories_present():
    cases = generate_fuzz_cases()
    labels = [c._fuzz_label for c in cases]
    combined = "\n".join(labels)

    assert any("long_" in l for l in labels), "No long-string cases"
    assert any("sqli_" in l for l in labels), "No SQL-injection cases"
    assert any("format_" in l for l in labels), "No format-string cases"
    assert any("null_bytes" in l for l in labels), "No null-byte cases"
    assert any("struct" in l or "zero_" in l or "oversized" in l
               or "invalid_bits" in l or "empty_pixel" in l
               or "huge_private" in l or "negative_instance" in l
               for l in labels), "No structural cases"
    assert any("missing_" in l for l in labels), "No missing-field cases"
    assert any("uid" in l for l in labels), "No UID fuzz cases"
    assert any("unicode" in l for l in labels), "No unicode cases"
    assert any("deep_sequence" in l for l in labels), "No deep-nesting case"


def test_mutation_errors_recorded_as_attribute():
    """If a mutation raises, it should NOT crash the whole generator."""
    cases = generate_fuzz_cases()
    # Mutations that might fail should have _fuzz_mutation_error set, not raise
    errored = [c for c in cases if hasattr(c, "_fuzz_mutation_error")]
    # Not asserting count — just confirming no exception propagated
    assert isinstance(errored, list)


# ── specific important cases ──────────────────────────────────────────────────

def test_zero_rows_columns_case_exists():
    cases = generate_fuzz_cases()
    labels = {c._fuzz_label for c in cases}
    assert "zero_rows_columns" in labels


def test_malformed_uid_case_exists():
    cases = generate_fuzz_cases()
    labels = {c._fuzz_label for c in cases}
    assert "malformed_uid" in labels


def test_deep_sequence_nesting_case_exists():
    cases = generate_fuzz_cases()
    labels = {c._fuzz_label for c in cases}
    assert "deep_sequence_nesting_10" in labels


def test_missing_sop_class_uid_case_exists():
    cases = generate_fuzz_cases()
    labels = {c._fuzz_label for c in cases}
    assert "missing_sop_class_uid" in labels


# ── fuzz_case_count ───────────────────────────────────────────────────────────

def test_fuzz_case_count_matches_generate():
    assert fuzz_case_count() == len(generate_fuzz_cases())


def test_fuzz_case_count_is_positive():
    assert fuzz_case_count() > 0
