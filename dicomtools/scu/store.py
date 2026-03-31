"""
C-STORE SCU  —  send DICOM files to a Storage SCP.
"""
import logging
from pathlib import Path
from typing import List, Tuple

import pydicom
from pynetdicom import AE, AllStoragePresentationContexts
from pynetdicom.sop_class import Verification

from dicomtools.target import DicomTarget

LOG = logging.getLogger(__name__)


def c_store(
    target: DicomTarget,
    paths: List[str],
    timeout: int = 30,
) -> Tuple[int, int]:
    """
    Send DICOM file(s) via C-STORE to *target*.

    Returns (sent_ok, sent_fail) counts.
    """
    ae = AE(ae_title=target.calling_aet)
    ae.requested_contexts = AllStoragePresentationContexts
    ae.add_requested_context(Verification)
    ae.acse_timeout    = timeout
    ae.network_timeout = timeout

    LOG.info(f"Connecting to {target.called_aet}@{target.host}:{target.port} ...")
    assoc = ae.associate(target.host, target.port, ae_title=target.called_aet)
    if not assoc.is_established:
        LOG.error("Association rejected / failed")
        return 0, len(paths)

    ok = fail = 0
    for raw_path in paths:
        p = Path(raw_path)
        if not p.exists():
            LOG.warning(f"  [{p.name}] file not found — skipped")
            fail += 1
            continue

        try:
            ds = pydicom.dcmread(str(p))
        except Exception as exc:
            LOG.warning(f"  [{p.name}] cannot read DICOM: {exc}")
            fail += 1
            continue

        LOG.info(f"  [{p.name}]  SOP={getattr(ds, 'SOPInstanceUID', '?')}  "
                 f"mod={getattr(ds, 'Modality', '??')}")

        status = assoc.send_c_store(ds)
        if status and status.Status == 0x0000:
            LOG.success(f"           -> stored ok")  # type: ignore[attr-defined]
            ok += 1
        else:
            code = f"0x{status.Status:04X}" if status else "no response"
            LOG.error(f"           -> failed  status={code}")
            fail += 1

    assoc.release()
    LOG.success(f"Done  ok={ok}  fail={fail}")  # type: ignore[attr-defined]
    return ok, fail
