"""Tests for dicomtools.pentest.generator."""
import pytest
from pydicom.dataset import Dataset
from pydicom.uid import generate_uid

from dicomtools.pentest.generator import make_instance, generate_dataset, make_worklist


# ── make_instance ─────────────────────────────────────────────────────────────

MINIMAL_ARGS = dict(
    patient_id   = "PAT001",
    patient_name = "SMITH^JOHN",
    patient_dob  = "19800101",
    patient_sex  = "M",
    study_uid    = generate_uid(),
    study_date   = "20260101",
    study_desc   = "Test Study",
    accession    = "ACC001",
    series_uid   = generate_uid(),
    series_num   = 1,
    modality     = "CT",
    instance_num = 1,
)


def test_make_instance_returns_dataset():
    ds = make_instance(**MINIMAL_ARGS)
    assert isinstance(ds, Dataset)


def test_make_instance_patient_fields():
    ds = make_instance(**MINIMAL_ARGS)
    assert str(ds.PatientID) == "PAT001"
    assert str(ds.PatientBirthDate) == "19800101"
    assert str(ds.PatientSex) == "M"


def test_make_instance_study_fields():
    ds = make_instance(**MINIMAL_ARGS)
    assert str(ds.StudyDate) == "20260101"
    assert str(ds.StudyDescription) == "Test Study"
    assert str(ds.AccessionNumber) == "ACC001"


def test_make_instance_series_fields():
    ds = make_instance(**MINIMAL_ARGS)
    assert str(ds.Modality) == "CT"
    assert str(ds.SeriesNumber) == "1"


def test_make_instance_sop_fields():
    ds = make_instance(**MINIMAL_ARGS)
    assert hasattr(ds, "SOPClassUID")
    assert hasattr(ds, "SOPInstanceUID")
    # UIDs are non-empty
    assert len(str(ds.SOPInstanceUID)) > 0
    assert len(str(ds.SOPClassUID)) > 0


def test_make_instance_pixel_data():
    ds = make_instance(**MINIMAL_ARGS)
    assert ds.Rows == 64
    assert ds.Columns == 64
    assert ds.BitsAllocated == 8
    assert len(ds.PixelData) == 64 * 64


def test_make_instance_known_modalities():
    for mod in ["US", "CT", "MR", "DX", "CR", "NM", "PT"]:
        args = {**MINIMAL_ARGS, "modality": mod, "study_uid": generate_uid(), "series_uid": generate_uid()}
        ds = make_instance(**args)
        assert str(ds.Modality) == mod


def test_make_instance_unknown_modality_uses_secondary_capture():
    from dicomtools.pentest.generator import _SC_SOP
    args = {**MINIMAL_ARGS, "modality": "XX", "study_uid": generate_uid(), "series_uid": generate_uid()}
    ds = make_instance(**args)
    assert str(ds.SOPClassUID) == _SC_SOP


def test_make_instance_unique_sop_uids():
    """Two calls must produce different SOPInstanceUIDs."""
    ds1 = make_instance(**{**MINIMAL_ARGS, "study_uid": generate_uid(), "series_uid": generate_uid()})
    ds2 = make_instance(**{**MINIMAL_ARGS, "study_uid": generate_uid(), "series_uid": generate_uid()})
    assert str(ds1.SOPInstanceUID) != str(ds2.SOPInstanceUID)


def test_make_instance_file_meta():
    ds = make_instance(**MINIMAL_ARGS)
    assert hasattr(ds, "file_meta")
    assert hasattr(ds.file_meta, "TransferSyntaxUID")
    assert hasattr(ds.file_meta, "MediaStorageSOPClassUID")


# ── generate_dataset ──────────────────────────────────────────────────────────

def test_generate_dataset_default_count():
    ds_list = generate_dataset()
    # 10 patients × 2 studies × 2 series × 3 instances
    assert len(ds_list) == 10 * 2 * 2 * 3


def test_generate_dataset_custom_params():
    ds_list = generate_dataset(n_patients=2, studies_per_patient=1, series_per_study=1, instances_per_series=2)
    assert len(ds_list) == 2 * 1 * 1 * 2


def test_generate_dataset_returns_list_of_datasets():
    ds_list = generate_dataset(n_patients=1, studies_per_patient=1, series_per_study=1, instances_per_series=1)
    assert isinstance(ds_list, list)
    assert all(isinstance(ds, Dataset) for ds in ds_list)


def test_generate_dataset_reproducible():
    """Patient data fields (IDs, names, dates) are reproducible; UIDs are not."""
    a = generate_dataset(n_patients=2, seed=42)
    b = generate_dataset(n_patients=2, seed=42)
    assert len(a) == len(b)
    for da, db in zip(a, b):
        assert str(da.PatientID)   == str(db.PatientID)
        assert str(da.PatientName) == str(db.PatientName)
        assert str(da.StudyDate)   == str(db.StudyDate)
        assert str(da.Modality)    == str(db.Modality)


def test_generate_dataset_different_seeds_differ():
    a = generate_dataset(n_patients=3, seed=1)
    b = generate_dataset(n_patients=3, seed=2)
    # With different seeds, at least some UIDs should differ
    uids_a = {str(ds.StudyInstanceUID) for ds in a}
    uids_b = {str(ds.StudyInstanceUID) for ds in b}
    assert uids_a != uids_b


def test_generate_dataset_modalities_respected():
    ds_list = generate_dataset(modalities=["CT"], n_patients=2, studies_per_patient=2,
                               series_per_study=1, instances_per_series=1)
    for ds in ds_list:
        assert str(ds.Modality) == "CT"


def test_generate_dataset_patient_ids_are_sim_prefixed():
    ds_list = generate_dataset(n_patients=3, studies_per_patient=1, series_per_study=1, instances_per_series=1)
    pids = {str(ds.PatientID) for ds in ds_list}
    assert all(pid.startswith("SIM") for pid in pids)


# ── make_worklist ─────────────────────────────────────────────────────────────

def test_make_worklist_count():
    items = make_worklist(5)
    assert len(items) == 5


def test_make_worklist_returns_datasets():
    items = make_worklist(3)
    assert all(isinstance(item, Dataset) for item in items)


def test_make_worklist_has_required_fields():
    items = make_worklist(1)
    ds = items[0]
    assert hasattr(ds, "PatientName")
    assert hasattr(ds, "PatientID")
    assert hasattr(ds, "AccessionNumber")
    assert hasattr(ds, "StudyInstanceUID")
    assert hasattr(ds, "ScheduledProcedureStepSequence")


def test_make_worklist_scheduled_step():
    items = make_worklist(1)
    step = items[0].ScheduledProcedureStepSequence[0]
    assert hasattr(step, "Modality")
    assert hasattr(step, "ScheduledProcedureStepStartDate")
    assert hasattr(step, "ScheduledStationAETitle")


def test_make_worklist_modalities_respected():
    items = make_worklist(10, modalities=["US"])
    for item in items:
        step = item.ScheduledProcedureStepSequence[0]
        assert str(step.Modality) == "US"


def test_make_worklist_reproducible():
    a = make_worklist(5, seed=42)
    b = make_worklist(5, seed=42)
    for da, db in zip(a, b):
        assert str(da.PatientID) == str(db.PatientID)
        assert str(da.AccessionNumber) == str(db.AccessionNumber)
