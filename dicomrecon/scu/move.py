"""
C-MOVE SCU  —  request a PACS to send matching instances to a destination AE.
"""
import logging
from typing import Dict, Optional, Tuple

from pydicom.dataset import Dataset
from pynetdicom import AE
from pynetdicom.sop_class import (
    PatientRootQueryRetrieveInformationModelMove,
    StudyRootQueryRetrieveInformationModelMove,
)

from dicomrecon.target import DicomTarget

LOG = logging.getLogger(__name__)

MODELS = {
    "patient": PatientRootQueryRetrieveInformationModelMove,
    "study":   StudyRootQueryRetrieveInformationModelMove,
}


def _build_identifier(level: str, filters: Dict[str, str]) -> Dataset:
    ds = Dataset()
    ds.QueryRetrieveLevel = level.upper()
    for k, v in filters.items():
        try:
            setattr(ds, k, v)
        except AttributeError:
            LOG.warning(f"Unknown keyword '{k}' — ignored")
    return ds


def c_move(
    target: DicomTarget,
    destination_aet: str,
    level: str = "study",
    filters: Optional[Dict[str, str]] = None,
    timeout: int = 30,
) -> Tuple[int, int, int]:
    """
    Send a C-MOVE to *target*, requesting it to push matching instances
    to *destination_aet*.

    Returns (completed, failed, warning) sub-operation counts.
    """
    filters = filters or {}
    model = MODELS.get(level.lower(), StudyRootQueryRetrieveInformationModelMove)

    ae = AE(ae_title=target.calling_aet)
    ae.add_requested_context(model)
    ae.acse_timeout    = timeout
    ae.network_timeout = timeout

    LOG.info(
        f"C-MOVE ({level.upper()}) -> {target.called_aet}@{target.host}:{target.port}"
        f"  dest={destination_aet}"
    )

    assoc = ae.associate(target.host, target.port, ae_title=target.called_aet)
    if not assoc.is_established:
        LOG.error("Association rejected / failed")
        return 0, 0, 0

    identifier = _build_identifier(level, filters)
    completed = failed = warning = 0

    for status, identifier in assoc.send_c_move(identifier, destination_aet, model):
        if status is None:
            LOG.error("Connection lost during C-MOVE")
            break
        s = status.Status
        if s == 0xFF00:
            LOG.debug("  [pending] sub-operation in progress")
        elif s == 0x0000:
            completed = getattr(status, "NumberOfCompletedSuboperations", 0) or completed
            failed    = getattr(status, "NumberOfFailedSuboperations",    0) or failed
            warning   = getattr(status, "NumberOfWarningSuboperations",   0) or warning
            break
        else:
            LOG.warning(f"C-MOVE status=0x{s:04X}")

    assoc.release()
    LOG.info(f"  completed={completed}  failed={failed}  warning={warning}")
    return completed, failed, warning
