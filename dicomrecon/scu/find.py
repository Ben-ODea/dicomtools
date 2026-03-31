"""
C-FIND SCU  —  query a DICOM PACS (Patient/Study/Series/Image level).
"""
import logging
from typing import Dict, Any, List, Optional

import pydicom
from pydicom.dataset import Dataset
from pynetdicom import AE
from pynetdicom.sop_class import (
    PatientRootQueryRetrieveInformationModelFind,
    StudyRootQueryRetrieveInformationModelFind,
    ModalityWorklistInformationFind,
)

from dicomrecon.target import DicomTarget

LOG = logging.getLogger(__name__)

QUERY_MODELS = {
    "patient": PatientRootQueryRetrieveInformationModelFind,
    "study":   StudyRootQueryRetrieveInformationModelFind,
    "worklist": ModalityWorklistInformationFind,
}

LEVEL_MAP = {
    "patient": "PATIENT",
    "study":   "STUDY",
    "series":  "SERIES",
    "image":   "IMAGE",
}


def _build_query(level: str, filters: Dict[str, str]) -> Dataset:
    ds = Dataset()
    if level != "worklist":
        ds.QueryRetrieveLevel = LEVEL_MAP.get(level, "STUDY")

    # Blank defaults so the SCP returns them
    ds.PatientID          = ""
    ds.PatientName        = ""
    ds.StudyInstanceUID   = ""
    ds.StudyDate          = ""
    ds.StudyDescription   = ""
    ds.Modality           = ""
    ds.AccessionNumber    = ""
    ds.SeriesInstanceUID  = ""
    ds.SOPInstanceUID     = ""

    # Worklist-specific
    if level == "worklist":
        ds.ScheduledProcedureStepSequence = pydicom.Sequence([Dataset()])
        ds.ScheduledProcedureStepSequence[0].ScheduledStationAETitle = ""
        ds.ScheduledProcedureStepSequence[0].ScheduledProcedureStepStartDate = ""
        ds.ScheduledProcedureStepSequence[0].Modality = ""
        ds.RequestedProcedureID   = ""
        ds.RequestedProcedureDescription = ""

    for k, v in filters.items():
        try:
            setattr(ds, k, v)
        except AttributeError:
            LOG.warning(f"Unknown DICOM keyword '{k}' — ignored")

    return ds


def c_find(
    target: DicomTarget,
    level: str = "study",
    filters: Optional[Dict[str, str]] = None,
    timeout: int = 30,
) -> List[Dataset]:
    """
    Send a C-FIND to *target*.

    Parameters
    ----------
    level:   "patient" | "study" | "series" | "image" | "worklist"
    filters: dict of DICOM keyword -> value  (e.g. {"PatientID": "12345"})

    Returns list of matching Datasets.
    """
    filters = filters or {}
    model_level = "study" if level in ("series", "image") else level
    model = QUERY_MODELS.get(model_level, StudyRootQueryRetrieveInformationModelFind)

    ae = AE(ae_title=target.calling_aet)
    ae.add_requested_context(model)
    ae.acse_timeout    = timeout
    ae.network_timeout = timeout

    LOG.info(f"C-FIND ({level.upper()}) -> {target.called_aet}@{target.host}:{target.port}")
    if filters:
        LOG.info(f"  filters: { {k: v for k,v in filters.items()} }")

    assoc = ae.associate(target.host, target.port, ae_title=target.called_aet)
    if not assoc.is_established:
        LOG.error("Association rejected / failed")
        return []

    query = _build_query(level, filters)
    results: List[Dataset] = []

    for status, identifier in assoc.send_c_find(query, model):
        if status is None:
            LOG.error("Connection timed out or dropped during C-FIND")
            break
        if status.Status in (0xFF00, 0xFF01):  # Pending
            if identifier:
                results.append(identifier)
        elif status.Status == 0x0000:
            break  # Success, no more results
        else:
            LOG.warning(f"C-FIND status=0x{status.Status:04X}")
            break

    assoc.release()
    LOG.info(f"  -> {len(results)} match(es)")
    return results
