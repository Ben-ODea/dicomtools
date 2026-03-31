"""
Multi-service DICOM SCP — C-ECHO, C-STORE, C-FIND, C-MOVE, C-GET, Worklist.
"""
import fnmatch
import json
import logging
from pydicom.sequence import Sequence as DicomSequence
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pynetdicom import AE, AllStoragePresentationContexts, evt
from pynetdicom.sop_class import (
    ModalityWorklistInformationFind,
    PatientRootQueryRetrieveInformationModelFind,
    PatientRootQueryRetrieveInformationModelGet,
    PatientRootQueryRetrieveInformationModelMove,
    StudyRootQueryRetrieveInformationModelFind,
    StudyRootQueryRetrieveInformationModelGet,
    StudyRootQueryRetrieveInformationModelMove,
    Verification,
)

LOG = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _attr(ds: Dataset, keyword: str, default: str = "") -> str:
    return str(getattr(ds, keyword, default))


def _matches(ds: Dataset, query: Dataset) -> bool:
    """Simple wildcard / exact matching against a C-FIND identifier."""
    for elem in query:
        if elem.keyword in ("QueryRetrieveLevel", "SpecificCharacterSet"):
            continue
        if not elem.value:
            continue  # empty == wildcard, skip
        if isinstance(elem.value, DicomSequence):
            continue  # sequence matching not supported; treat as wildcard

        ds_val = _attr(ds, elem.keyword).upper()
        q_val  = str(elem.value).upper()

        if "*" in q_val or "?" in q_val:
            if not fnmatch.fnmatch(ds_val, q_val):
                return False
        elif ds_val != q_val:
            return False
    return True


def _project(ds: Dataset, query: Dataset) -> Dataset:
    """Return a response dataset containing only the queried attributes."""
    out = Dataset()
    for elem in query:
        kw = elem.keyword
        if kw:
            setattr(out, kw, getattr(ds, kw, ""))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# SCP server class
# ─────────────────────────────────────────────────────────────────────────────

class DicomSCP:
    """
    Configurable multi-service DICOM SCP.

    Usage
    -----
    scp = DicomSCP(ae_title="TESTSCP", host="0.0.0.0", port=11112)
    scp.enable_worklist = True
    scp.load_worklist("worklist.json")
    scp.start()          # blocks; Ctrl-C to stop
    """

    def __init__(
        self,
        ae_title:  str = "DICOMRECON",
        host:      str = "0.0.0.0",
        port:      int = 11112,
    ) -> None:
        self.ae_title  = ae_title
        self.host      = host
        self.port      = port

        # ── storage
        self.store_dir: Path           = Path("./received")
        self.save_files: bool          = True
        self._index: Dict[str, Dataset] = {}   # SOPInstanceUID → Dataset

        # ── worklist
        self.worklist: List[Dataset]   = []

        # ── known AEs for C-MOVE (aet → (host, port))
        self.known_aets: Dict[str, Tuple[str, int]] = {}

        # ── service toggles
        self.enable_echo:     bool = True
        self.enable_store:    bool = True
        self.enable_find:     bool = True
        self.enable_move:     bool = True
        self.enable_get:      bool = True
        self.enable_worklist: bool = False

        self._ae: Optional[AE] = None

    # ── configuration helpers ─────────────────────────────────────────────

    def load_worklist(self, path: str) -> None:
        """Load worklist from a JSON file (list of dicts) or .dcm file."""
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Worklist file not found: {path}")

        if p.suffix.lower() == ".json":
            with open(p) as fh:
                items = json.load(fh)
            for item in items:
                ds = Dataset()
                for k, v in item.items():
                    try:
                        setattr(ds, k, v)
                    except Exception:
                        pass
                self.worklist.append(ds)
        else:
            self.worklist.append(pydicom.dcmread(str(p)))

        LOG.info(f"Loaded {len(self.worklist)} worklist item(s) from {p}")

    def index_dir(self, path: str) -> int:
        """Pre-populate the in-memory index from a directory of DICOM files."""
        count = 0
        for fp in Path(path).rglob("*.dcm"):
            try:
                ds = pydicom.dcmread(str(fp))
                uid = str(getattr(ds, "SOPInstanceUID", fp.stem))
                self._index[uid] = ds
                count += 1
            except Exception as exc:
                LOG.warning(f"Cannot index {fp}: {exc}")
        LOG.info(f"Indexed {count} file(s) from {path}")
        return count

    # ── helpers ───────────────────────────────────────────────────────────

    @staticmethod
    def _peer(event) -> str:
        """Return 'AET @ IP:port' from any association event."""
        req  = event.assoc.requestor
        aet  = req.ae_title.strip() or "UNKNOWN"
        addr = req.address          or "?"
        port = req.port             or "?"
        return f"{aet} @ {addr}:{port}"

    # ── association lifecycle ─────────────────────────────────────────────

    def _handle_conn_open(self, event) -> None:
        addr = getattr(event, "address", ("?",))[0]
        LOG.debug(f"TCP       | connection from {addr}")

    def _handle_conn_close(self, event) -> None:
        LOG.debug("TCP       | connection closed")

    def _handle_requested(self, event) -> None:
        # AE title not yet parsed at this stage; log IP for low-level tracing only
        req  = event.assoc.requestor
        addr = req.address or "?"
        port = req.port    or "?"
        LOG.debug(f"ASSOC REQ | {addr}:{port} -> {event.assoc.acceptor.ae_title.strip()}")

    def _handle_accepted(self, event) -> None:
        peer   = self._peer(event)
        called = event.assoc.acceptor.ae_title.strip()
        LOG.info(f"ASSOC     | {peer} connected  (called {called})")

    def _handle_rejected(self, event) -> None:
        LOG.warning(f"ASSOC REJ | {self._peer(event)}")

    def _handle_released(self, event) -> None:
        LOG.info(f"ASSOC     | {self._peer(event)} released")

    def _handle_aborted(self, event) -> None:
        LOG.warning(f"ASSOC     | {self._peer(event)} aborted")

    # ── DICOM service handlers ────────────────────────────────────────────

    def _handle_echo(self, event) -> int:
        LOG.success(  # type: ignore[attr-defined]
            f"C-ECHO    | {self._peer(event)}"
        )
        return 0x0000

    def _handle_store(self, event) -> int:
        ds           = event.dataset
        ds.file_meta = event.file_meta
        uid          = str(getattr(ds, "SOPInstanceUID", "unknown"))
        modality     = _attr(ds, "Modality",          "XX")
        patient_id   = _attr(ds, "PatientID",         "UNKNOWN")
        patient_name = _attr(ds, "PatientName",        "")
        study_uid    = _attr(ds, "StudyInstanceUID",   "")
        study_date   = _attr(ds, "StudyDate",          "")
        accession    = _attr(ds, "AccessionNumber",    "")
        series_uid   = _attr(ds, "SeriesInstanceUID",  "")
        series_desc  = _attr(ds, "SeriesDescription",  "")
        series_no    = _attr(ds, "SeriesNumber",       "")
        inst_no      = _attr(ds, "InstanceNumber",     "")
        sop_class    = _attr(ds, "SOPClassUID",        "")
        peer         = self._peer(event)

        LOG.success(  # type: ignore[attr-defined]
            f"C-STORE   | {peer}"
            f"  mod={modality}  patient={patient_id}"
            + (f" ({patient_name})" if patient_name else "")
        )
        LOG.info(
            f"            sop={uid}"
            + (f"  study={study_uid}"  if study_uid  else "")
            + (f"  date={study_date}"  if study_date  else "")
            + (f"  acc={accession}"    if accession   else "")
        )
        LOG.info(
            f"            series={series_uid}"
            + (f" ({series_desc})"     if series_desc else "")
            + (f"  series#={series_no}" if series_no  else "")
            + (f"  inst#={inst_no}"    if inst_no     else "")
            + (f"  class={sop_class}"  if sop_class   else "")
        )
        self._index[uid] = ds

        if self.save_files:
            self.store_dir.mkdir(parents=True, exist_ok=True)
            ts   = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = self.store_dir / f"{ts}_{modality}_{uid}.dcm"
            try:
                ds.save_as(str(dest), write_like_original=False)
                size_kb = dest.stat().st_size / 1024
                LOG.info(f"            saved -> {dest.name}  ({size_kb:.1f} KB)")
            except Exception as exc:
                LOG.warning(f"            save failed: {exc}")

        return 0x0000

    def _handle_find(self, event):
        """Generator: handle C-FIND (Q/R and worklist)."""
        identifier = event.identifier
        peer       = self._peer(event)
        sop_class  = event.request.AffectedSOPClassUID

        if sop_class == ModalityWorklistInformationFind:
            LOG.info(f"C-FIND    | {peer}  worklist")
            source = self.worklist
        else:
            level = _attr(identifier, "QueryRetrieveLevel", "STUDY")
            LOG.info(f"C-FIND    | {peer}  level={level}")
            source = list(self._index.values())

        count = 0
        for ds in source:
            if _matches(ds, identifier):
                count += 1
                yield 0xFF00, _project(ds, identifier)

        LOG.success(f"            {count} match(es) returned")  # type: ignore[attr-defined]

    def _handle_move(self, event):
        """Generator: handle C-MOVE."""
        destination = event.move_destination.strip()
        identifier  = event.identifier
        peer        = self._peer(event)
        LOG.info(f"C-MOVE    | {peer}  dest={destination}")

        if destination not in self.known_aets:
            LOG.warning(f"            AET '{destination}' not in known AE map")
            yield None
            return

        dest_host, dest_port = self.known_aets[destination]
        LOG.info(f"            forwarding to {destination} @ {dest_host}:{dest_port}")
        yield (dest_host, dest_port)

        sent = 0
        for ds in self._index.values():
            if _matches(ds, identifier):
                sent += 1
                LOG.info(f"            -> {_attr(ds, 'SOPInstanceUID', '?')}  [{sent}]")
                yield 0xFF00, ds

    def _handle_get(self, event):
        """Generator: handle C-GET."""
        identifier = event.identifier
        peer       = self._peer(event)

        matches = [ds for ds in self._index.values() if _matches(ds, identifier)]
        LOG.info(f"C-GET     | {peer}  {len(matches)} instance(s) to send")
        yield len(matches)

        for i, ds in enumerate(matches, start=1):
            uid = _attr(ds, "SOPInstanceUID", "?")
            mod = _attr(ds, "Modality", "??")
            LOG.info(f"            [{i}/{len(matches)}] {mod}  sop={uid}")
            yield 0xFF00, ds

        LOG.success(  # type: ignore[attr-defined]
            f"            C-GET complete  {len(matches)} instance(s) sent"
        )

    # ── startup ───────────────────────────────────────────────────────────

    def _build_ae(self) -> Tuple[AE, list]:
        ae       = AE(ae_title=self.ae_title)
        handlers = [
            # TCP-level (debug only — no AE title available yet)
            (evt.EVT_CONN_OPEN,   self._handle_conn_open),
            (evt.EVT_CONN_CLOSE,  self._handle_conn_close),
            # Association lifecycle (AE title + IP available)
            (evt.EVT_REQUESTED,   self._handle_requested),
            (evt.EVT_ACCEPTED,    self._handle_accepted),
            (evt.EVT_REJECTED,    self._handle_rejected),
            (evt.EVT_RELEASED,    self._handle_released),
            (evt.EVT_ABORTED,     self._handle_aborted),
        ]

        if self.enable_echo:
            ae.add_supported_context(Verification)
            handlers.append((evt.EVT_C_ECHO, self._handle_echo))

        if self.enable_store:
            for ctx in AllStoragePresentationContexts:
                ae.add_supported_context(ctx.abstract_syntax)
            handlers.append((evt.EVT_C_STORE, self._handle_store))

        if self.enable_find or self.enable_worklist:
            ae.add_supported_context(PatientRootQueryRetrieveInformationModelFind)
            ae.add_supported_context(StudyRootQueryRetrieveInformationModelFind)
            if self.enable_worklist:
                ae.add_supported_context(ModalityWorklistInformationFind)
            handlers.append((evt.EVT_C_FIND, self._handle_find))

        if self.enable_move:
            ae.add_supported_context(PatientRootQueryRetrieveInformationModelMove)
            ae.add_supported_context(StudyRootQueryRetrieveInformationModelMove)
            handlers.append((evt.EVT_C_MOVE, self._handle_move))

        if self.enable_get:
            ae.add_supported_context(PatientRootQueryRetrieveInformationModelGet)
            ae.add_supported_context(StudyRootQueryRetrieveInformationModelGet)
            for ctx in AllStoragePresentationContexts:
                ae.add_supported_context(ctx.abstract_syntax)
            handlers.append((evt.EVT_C_GET, self._handle_get))

        return ae, handlers

    def start(self, block: bool = True) -> None:
        """Start the SCP. Set block=False to run in a background thread."""
        if self.save_files and self.enable_store:
            self.store_dir.mkdir(parents=True, exist_ok=True)

        ae, handlers = self._build_ae()
        self._ae = ae

        services = ", ".join(filter(None, [
            "C-ECHO"    if self.enable_echo     else "",
            "C-STORE"   if self.enable_store    else "",
            "C-FIND"    if self.enable_find     else "",
            "C-MOVE"    if self.enable_move     else "",
            "C-GET"     if self.enable_get      else "",
            "WORKLIST"  if self.enable_worklist else "",
        ]))
        LOG.info(f"AE Title  : {self.ae_title}")
        LOG.info(f"Listen    : {self.host}:{self.port}")
        LOG.info(f"Services  : {services}")
        if self.enable_store:
            if self.save_files:
                LOG.info(f"Storage   : {self.store_dir.resolve()}")
            else:
                LOG.info("Storage   : memory only (not saving to disk)")

        ae.start_server((self.host, self.port), block=block, evt_handlers=handlers)

    def stop(self) -> None:
        if self._ae:
            self._ae.shutdown()
            LOG.info("SCP stopped")
