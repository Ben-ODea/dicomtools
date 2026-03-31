"""
storereject — C-STORE rejection SCP.
  python -m dicomrecon storereject

Accepts DICOM associations but returns configurable failure status codes
for C-STORE operations.  Tests device error handling and retry logic.

Common failure codes
--------------------
  0xA700  Out of Resources                  (default)
  0xA900  Data Set Does Not Match SOP Class
  0xC000  Cannot Understand
  0x0122  SOP Class Not Supported
  0xB000  Coercion of Data Elements (warning — treated as success by many)
"""
import argparse
import sys
import threading
import time
from pathlib import Path

import dicomrecon.logger as logger
from dicomrecon.version    import BANNER
from dicomrecon.scp.server import DicomSCP

_STATUS_CODES = {
    "0xA700": 0xA700,
    "0xA900": 0xA900,
    "0xC000": 0xC000,
    "0x0122": 0x0122,
    "0xB000": 0xB000,
    "0x0000": 0x0000,
}


def _parse_status(s: str) -> int:
    if s in _STATUS_CODES:
        return _STATUS_CODES[s]
    try:
        return int(s, 16) if s.startswith("0x") else int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid status code: {s!r}")


class StoreRejectSCP(DicomSCP):
    """DicomSCP subclass that returns configurable failure status for C-STORE."""

    def __init__(self, ae_title: str, host: str, port: int) -> None:
        super().__init__(ae_title, host, port)
        self.reject_status: int   = 0xA700
        self.accept_first:  int   = 0
        self.abort_after:   int   = 0
        self.delay:         float = 0.0
        self._store_count:  int   = 0
        self._lock                = threading.Lock()

    def _handle_store(self, event) -> int:
        ds   = event.dataset
        uid  = str(getattr(ds, "SOPInstanceUID", "?"))
        peer = self._peer(event)

        with self._lock:
            self._store_count += 1
            count = self._store_count

        logger.LOG.info(
            f"C-STORE   | {peer}  #{count}  sop={uid}"
        )

        if self.delay > 0:
            time.sleep(self.delay)

        # Abort-after threshold
        if self.abort_after > 0 and count >= self.abort_after:
            logger.LOG.warning(
                f"  -> ABORT  (abort-after threshold {self.abort_after} reached)"
            )
            event.assoc.abort()
            return 0xA700   # ignored after abort, but must return int

        # Accept-first window
        if self.accept_first > 0 and count <= self.accept_first:
            logger.LOG.success(  # type: ignore[attr-defined]
                f"  -> ACCEPTED  (within accept-first={self.accept_first} window)"
            )
            return 0x0000

        logger.LOG.warning(
            f"  -> REJECTED  status=0x{self.reject_status:04X}"
        )
        return self.reject_status


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomrecon storereject",
        add_help=True,
        description=(
            "C-STORE rejection SCP.\n\n"
            "Accepts associations and C-STORE PDUs but returns failure status,\n"
            "testing how the sending device handles PACS rejection:\n"
            "  - Does it retry? How many times?\n"
            "  - Does it queue locally and retry later?\n"
            "  - Does it alert the user?\n"
            "  - Does it silently drop the data?"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    bind = parser.add_argument_group("binding")
    bind.add_argument("-aet", "--ae-title", default="REJECTSCP", metavar="AET")
    bind.add_argument("-p",   "--port",     type=int, default=11112, metavar="PORT")
    bind.add_argument("-H",   "--host",     default="0.0.0.0",      metavar="HOST")

    sto = parser.add_argument_group("storage options")
    sto.add_argument("--store-dir", default="./received", metavar="DIR",
                     help="directory for received DICOM files (default: ./received)")
    sto.add_argument("--no-save",   action="store_true",
                     help="don't write received files to disk")

    rej = parser.add_argument_group("rejection options")
    rej.add_argument(
        "--status", default="0xA700", metavar="CODE",
        help=(
            "DICOM failure status code to return (default: 0xA700)\n"
            "  0xA700  Out of Resources\n"
            "  0xA900  Data Set Does Not Match SOP Class\n"
            "  0xC000  Cannot Understand\n"
            "  0x0122  SOP Class Not Supported"
        ),
    )
    rej.add_argument("--accept-first", type=int, default=0, metavar="N",
                     help="accept first N C-STOREs, then reject (0=reject all)")
    rej.add_argument("--abort-after",  type=int, default=0, metavar="N",
                     help="abort association after receiving N C-STOREs (0=never)")
    rej.add_argument("--delay",        type=float, default=0.0, metavar="SECS",
                     help="sleep N seconds before responding (simulate slowness)")

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    try:
        reject_status = _parse_status(options.status)
    except argparse.ArgumentTypeError as exc:
        logger.LOG.error(str(exc))
        sys.exit(1)

    server = StoreRejectSCP(
        ae_title = options.ae_title.upper(),
        host     = options.host,
        port     = options.port,
    )
    server.reject_status  = reject_status
    server.accept_first   = options.accept_first
    server.abort_after    = options.abort_after
    server.delay          = options.delay
    server.enable_find    = False
    server.enable_move    = False
    server.enable_get     = False
    server.save_files     = not options.no_save
    server.store_dir      = Path(options.store_dir)

    logger.LOG.info(f"AE Title  : {options.ae_title.upper()}")
    logger.LOG.info(f"Listen    : {options.host}:{options.port}")
    logger.LOG.info(f"Services  : C-STORE (C-ECHO, C-FIND, C-MOVE, C-GET disabled)")
    logger.LOG.warning(
        f"Reject    : status=0x{reject_status:04X}"
        + (f"  accept_first={options.accept_first}" if options.accept_first else "")
        + (f"  abort_after={options.abort_after}"   if options.abort_after  else "")
        + (f"  delay={options.delay}s"              if options.delay        else "")
    )
    if not options.no_save:
        logger.LOG.info(f"Storage   : {Path(options.store_dir).resolve()}")
    else:
        logger.LOG.info("Storage   : memory only (not saving to disk)")

    try:
        server.start(block=True)
    except KeyboardInterrupt:
        logger.LOG.info("Interrupted — shutting down")
        server.stop()
    except Exception as exc:
        logger.LOG.error(f"Fatal: {exc}")
        if options.debug:
            raise
        sys.exit(1)
