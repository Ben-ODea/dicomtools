"""
Tests for DicomSCP helpers and initialisation.

All tests are network-free — they exercise:
  _attr(), _matches(), _project()   (module-level helpers)
  DicomSCP.__init__()               (configuration only)
  DicomSCP.load_worklist()          (JSON / DCM)
  DicomSCP.index_dir()              (filesystem)
"""
import json
import tempfile
from pathlib import Path

import pydicom
import pytest
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

from dicomrecon.scp.server import DicomSCP, _attr, _matches, _project


# ── helpers ────────────────────────────────────────────────────────────────────

def _ds(**kwargs) -> Dataset:
    """Quick Dataset builder."""
    ds = Dataset()
    for k, v in kwargs.items():
        setattr(ds, k, v)
    return ds


def _write_dcm(path: Path, **kwargs) -> None:
    """Write a minimal DICOM file to *path*."""
    sop_uid = generate_uid()
    file_meta = FileMetaDataset()
    file_meta.MediaStorageSOPClassUID    = "1.2.840.10008.5.1.4.1.1.2"
    file_meta.MediaStorageSOPInstanceUID = sop_uid
    file_meta.TransferSyntaxUID          = ExplicitVRLittleEndian
    ds = Dataset()
    ds.file_meta = file_meta
    ds.SOPClassUID    = "1.2.840.10008.5.1.4.1.1.2"
    ds.SOPInstanceUID = sop_uid
    ds.PatientID      = kwargs.get("PatientID", "TEST001")
    ds.PatientName    = kwargs.get("PatientName", "TEST^PATIENT")
    ds.StudyInstanceUID = generate_uid()
    ds.SeriesInstanceUID = generate_uid()
    ds.Modality       = kwargs.get("Modality", "CT")
    ds.Rows = ds.Columns = 2
    ds.BitsAllocated = ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.PixelData = b"\x00\x00\x00\x00"
    ds.save_as(str(path), write_like_original=False)


# ── _attr ──────────────────────────────────────────────────────────────────────

def test_attr_existing_field():
    ds = _ds(PatientID="12345")
    assert _attr(ds, "PatientID") == "12345"


def test_attr_missing_field_default():
    ds = _ds()
    assert _attr(ds, "PatientID") == ""


def test_attr_custom_default():
    ds = _ds()
    assert _attr(ds, "Modality", "CT") == "CT"


def test_attr_converts_to_string():
    ds = _ds(SeriesNumber=7)
    result = _attr(ds, "SeriesNumber")
    assert isinstance(result, str)


# ── _matches ───────────────────────────────────────────────────────────────────

def test_matches_exact_match():
    ds    = _ds(PatientID="12345", PatientName="SMITH^JOHN")
    query = _ds(PatientID="12345")
    assert _matches(ds, query)


def test_matches_exact_no_match():
    ds    = _ds(PatientID="12345")
    query = _ds(PatientID="99999")
    assert not _matches(ds, query)


def test_matches_empty_query_matches_all():
    ds    = _ds(PatientID="12345", PatientName="SMITH^JOHN")
    query = Dataset()
    assert _matches(ds, query)


def test_matches_wildcard_star():
    ds    = _ds(PatientID="SMITH12345")
    query = _ds(PatientID="SMITH*")
    assert _matches(ds, query)


def test_matches_wildcard_question():
    ds    = _ds(Modality="CT")
    query = _ds(Modality="C?")
    assert _matches(ds, query)


def test_matches_wildcard_no_match():
    ds    = _ds(PatientID="JONES12345")
    query = _ds(PatientID="SMITH*")
    assert not _matches(ds, query)


def test_matches_case_insensitive():
    """Matching is uppercased on both sides."""
    ds    = _ds(PatientID="abc123")
    query = _ds(PatientID="ABC123")
    assert _matches(ds, query)


def test_matches_skips_query_retrieve_level():
    """QueryRetrieveLevel in query should not filter results."""
    ds    = _ds(PatientID="12345")
    query = _ds(QueryRetrieveLevel="STUDY")
    assert _matches(ds, query)


def test_matches_skips_specific_character_set():
    ds    = _ds(PatientID="12345")
    query = _ds(SpecificCharacterSet="ISO_IR 6")
    assert _matches(ds, query)


def test_matches_empty_value_treated_as_wildcard():
    """An empty query value means 'return all' — must not filter."""
    ds    = _ds(PatientID="12345")
    query = _ds(PatientID="")
    assert _matches(ds, query)


def test_matches_multiple_criteria_all_must_match():
    ds    = _ds(PatientID="12345", Modality="CT")
    query = _ds(PatientID="12345", Modality="MR")
    assert not _matches(ds, query)


def test_matches_multiple_criteria_pass():
    ds    = _ds(PatientID="12345", Modality="CT")
    query = _ds(PatientID="12345", Modality="CT")
    assert _matches(ds, query)


# ── _project ───────────────────────────────────────────────────────────────────

def test_project_returns_requested_fields():
    ds    = _ds(PatientID="12345", PatientName="SMITH^JOHN", Modality="CT")
    query = _ds(PatientID="", PatientName="")
    out   = _project(ds, query)
    assert str(out.PatientID) == "12345"
    assert str(out.PatientName) == "SMITH^JOHN"


def test_project_omits_unrequested_fields():
    ds    = _ds(PatientID="12345", PatientName="SMITH^JOHN", Modality="CT")
    query = _ds(PatientID="")
    out   = _project(ds, query)
    assert not hasattr(out, "Modality") or str(getattr(out, "Modality", "")) == ""


def test_project_missing_field_returns_empty_string():
    ds    = _ds()
    query = _ds(PatientID="")
    out   = _project(ds, query)
    assert str(out.PatientID) == ""


# ── DicomSCP initialisation ───────────────────────────────────────────────────

def test_dicomscp_defaults():
    scp = DicomSCP()
    assert scp.ae_title == "DICOMRECON"
    assert scp.host == "0.0.0.0"
    assert scp.port == 11112


def test_dicomscp_custom_params():
    scp = DicomSCP(ae_title="TESTSCP", host="127.0.0.1", port=4242)
    assert scp.ae_title == "TESTSCP"
    assert scp.host == "127.0.0.1"
    assert scp.port == 4242


def test_dicomscp_service_toggles_default():
    scp = DicomSCP()
    assert scp.enable_echo   is True
    assert scp.enable_store  is True
    assert scp.enable_find   is True
    assert scp.enable_move   is True
    assert scp.enable_get    is True
    assert scp.enable_worklist is False


def test_dicomscp_index_empty_on_init():
    scp = DicomSCP()
    assert scp._index == {}


def test_dicomscp_worklist_empty_on_init():
    scp = DicomSCP()
    assert scp.worklist == []


def test_dicomscp_save_files_default():
    scp = DicomSCP()
    assert scp.save_files is True


# ── DicomSCP.load_worklist ────────────────────────────────────────────────────

def test_load_worklist_json():
    scp = DicomSCP()
    items = [
        {"PatientID": "WL001", "PatientName": "DOE^JANE", "AccessionNumber": "ACC001"},
        {"PatientID": "WL002", "PatientName": "SMITH^JOHN", "AccessionNumber": "ACC002"},
    ]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as fh:
        json.dump(items, fh)
        path = fh.name
    scp.load_worklist(path)
    assert len(scp.worklist) == 2
    assert str(scp.worklist[0].PatientID) == "WL001"
    assert str(scp.worklist[1].PatientID) == "WL002"


def test_load_worklist_json_empty():
    scp = DicomSCP()
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as fh:
        json.dump([], fh)
        path = fh.name
    scp.load_worklist(path)
    assert scp.worklist == []


def test_load_worklist_missing_file_raises():
    scp = DicomSCP()
    with pytest.raises(FileNotFoundError):
        scp.load_worklist("/nonexistent/path/worklist.json")


def test_load_worklist_dcm():
    scp = DicomSCP()
    with tempfile.NamedTemporaryFile(suffix=".dcm", delete=False) as fh:
        path = Path(fh.name)
    _write_dcm(path, PatientID="WLPAT")
    scp.load_worklist(str(path))
    assert len(scp.worklist) == 1


def test_load_worklist_accumulates():
    """Multiple calls should append, not replace."""
    scp = DicomSCP()
    for _ in range(3):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as fh:
            json.dump([{"PatientID": "WL"}], fh)
            path = fh.name
        scp.load_worklist(path)
    assert len(scp.worklist) == 3


# ── DicomSCP.index_dir ────────────────────────────────────────────────────────

def test_index_dir_counts_files():
    scp = DicomSCP()
    with tempfile.TemporaryDirectory() as d:
        _write_dcm(Path(d) / "a.dcm")
        _write_dcm(Path(d) / "b.dcm")
        count = scp.index_dir(d)
    assert count == 2


def test_index_dir_populates_index():
    scp = DicomSCP()
    with tempfile.TemporaryDirectory() as d:
        _write_dcm(Path(d) / "test.dcm", PatientID="IDX001")
        scp.index_dir(d)
    assert len(scp._index) == 1


def test_index_dir_keys_are_sop_uids():
    scp = DicomSCP()
    with tempfile.TemporaryDirectory() as d:
        _write_dcm(Path(d) / "test.dcm")
        scp.index_dir(d)
    for key in scp._index:
        assert len(key) > 0  # non-empty UID string


def test_index_dir_ignores_non_dcm():
    scp = DicomSCP()
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "readme.txt").write_text("not dicom")
        _write_dcm(Path(d) / "real.dcm")
        count = scp.index_dir(d)
    assert count == 1


def test_index_dir_handles_corrupt_file_gracefully():
    scp = DicomSCP()
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "corrupt.dcm").write_bytes(b"this is not dicom data")
        count = scp.index_dir(d)
    assert count == 0  # corrupt file skipped, no exception raised


def test_index_dir_recursive():
    scp = DicomSCP()
    with tempfile.TemporaryDirectory() as d:
        sub = Path(d) / "subdir"
        sub.mkdir()
        _write_dcm(Path(d) / "a.dcm")
        _write_dcm(sub / "b.dcm")
        count = scp.index_dir(d)
    assert count == 2
