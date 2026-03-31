"""
C-ECHO SCU  —  DICOM Verification (ping).
"""
import logging
import time

from pynetdicom import AE
from pynetdicom.sop_class import Verification

from dicomtools.target import DicomTarget

LOG = logging.getLogger(__name__)


def c_echo(target: DicomTarget, timeout: int = 30) -> bool:
    """
    Send a C-ECHO request to *target*.

    Returns True on Success (0x0000), False otherwise.
    """
    ae = AE(ae_title=target.calling_aet)
    ae.add_requested_context(Verification)
    ae.acse_timeout  = timeout
    ae.network_timeout = timeout

    LOG.info(f"Sending C-ECHO to {target.called_aet}@{target.host}:{target.port} ...")
    t0 = time.perf_counter()

    assoc = ae.associate(target.host, target.port, ae_title=target.called_aet)
    if not assoc.is_established:
        LOG.error("Association rejected / failed")
        return False

    status = assoc.send_c_echo()
    elapsed = (time.perf_counter() - t0) * 1000

    assoc.release()

    if status and status.Status == 0x0000:
        LOG.success(f"C-ECHO success  ({elapsed:.1f} ms)")  # type: ignore[attr-defined]
        return True
    else:
        code = f"0x{status.Status:04X}" if status else "no response"
        LOG.error(f"C-ECHO failed   status={code}  ({elapsed:.1f} ms)")
        return False
