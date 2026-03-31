"""
C-GET SCU  —  retrieve matching instances directly from a PACS.
"""
import logging
from pathlib import Path
from typing import Dict, Optional, Tuple

import pydicom
from pydicom.dataset import Dataset
from pynetdicom import AE, AllStoragePresentationContexts
from pynetdicom.sop_class import (
    PatientRootQueryRetrieveInformationModelGet,
    StudyRootQueryRetrieveInformationModelGet,
)

from dicomrecon.target import DicomTarget

LOG = logging.getLogger(__name__)

MODELS = {
    "patient": PatientRootQueryRetrieveInformationModelGet,
    "study":   StudyRootQueryRetrieveInformationModelGet,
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


def c_get(
    target: DicomTarget,
    level: str = "study",
    filters: Optional[Dict[str, str]] = None,
    output_dir: str = "./retrieved",
    timeout: int = 30,
) -> Tuple[int, int]:
    """
    Send a C-GET to *target*, receiving matching instances directly.

    Returns (received_ok, failed) counts.
    """
    filters  = filters or {}
    model    = MODELS.get(level.lower(), StudyRootQueryRetrieveInformationModelGet)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    ae = AE(ae_title=target.calling_aet)
    ae.add_requested_context(model)
    ae.requested_contexts += AllStoragePresentationContexts
    ae.acse_timeout    = timeout
    ae.network_timeout = timeout

    received: list[Dataset] = []

    def _handle_store(event):
        ds = event.dataset
        ds.file_meta = event.file_meta
        uid  = getattr(ds, "SOPInstanceUID", "unknown")
        mod  = getattr(ds, "Modality", "XX")
        path = out_path / f"{mod}_{uid}.dcm"
        ds.save_as(str(path), write_like_original=False)
        received.append(ds)
        LOG.info(f"  [GET] received {path.name}")
        return 0x0000

    from pynetdicom import evt as _evt
    handlers = [(_evt.EVT_C_STORE, _handle_store)]

    LOG.info(f"C-GET ({level.upper()}) -> {target.called_aet}@{target.host}:{target.port}")

    assoc = ae.associate(
        target.host, target.port,
        ae_title=target.called_aet,
        evt_handlers=handlers,
    )
    if not assoc.is_established:
        LOG.error("Association rejected / failed")
        return 0, 0

    identifier = _build_identifier(level, filters)
    ok = fail = 0

    for status, ds in assoc.send_c_get(identifier, model):
        if status is None:
            LOG.error("Connection lost during C-GET")
            break
        s = status.Status
        if s == 0x0000:
            ok   = getattr(status, "NumberOfCompletedSuboperations", len(received))
            fail = getattr(status, "NumberOfFailedSuboperations",    0)
            break
        elif s not in (0xFF00, 0xFF01):
            LOG.warning(f"C-GET status=0x{s:04X}")

    assoc.release()
    LOG.info(f"  received={ok}  failed={fail}  output={output_dir}")
    return ok, fail
