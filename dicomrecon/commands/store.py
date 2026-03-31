"""C-STORE SCU — python -m dicomrecon store"""
import argparse
import sys
from pathlib import Path

import dicomrecon.logger as logger
from dicomrecon.version   import BANNER
from dicomrecon.target    import parse_target
from dicomrecon.scu.store import c_store


def _collect_files(paths: list[str]) -> list[str]:
    files: list[str] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files.extend(str(f) for f in sorted(p.rglob("*.dcm")))
        else:
            files.append(str(p))
    return files


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomrecon store",
        add_help=True,
        description="DICOM C-STORE SCU  —  send DICOM files to a Storage SCP",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="[CALLED_AET@]host[:port]")
    parser.add_argument("files",  nargs="+", metavar="file",
                        help="DICOM file(s) or director(ies) to send")

    conn = parser.add_argument_group("connection options")
    conn.add_argument("-aec", "--calling-aet", default="DICOMRECON", metavar="AET")
    conn.add_argument("-t",   "--timeout",     type=int, default=30,  metavar="SECS")

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    try:
        target = parse_target(options.target, calling_aet=options.calling_aet)
    except ValueError as exc:
        logger.LOG.error(str(exc))
        sys.exit(1)

    files = _collect_files(options.files)
    if not files:
        logger.LOG.error("No DICOM files found")
        sys.exit(1)

    logger.LOG.info(f"Target  : {target}")
    logger.LOG.info(f"Files   : {len(files)}")
    logger.LOG.info(f"Timeout : {options.timeout}s")

    _, fail = c_store(target, files, timeout=options.timeout)
    sys.exit(0 if fail == 0 else 1)
