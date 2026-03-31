"""C-FIND SCU — python -m dicomtools find"""
import argparse
import sys

import dicomtools.logger as logger
from dicomtools.version  import BANNER
from dicomtools.target   import parse_target
from dicomtools.scu.find import c_find

try:
    from tabulate import tabulate
    _HAS_TABULATE = True
except ImportError:
    _HAS_TABULATE = False

_COLS = {
    "patient":  ["PatientID", "PatientName", "PatientBirthDate"],
    "study":    ["PatientID", "PatientName", "StudyDate",
                 "StudyDescription", "AccessionNumber", "StudyInstanceUID"],
    "series":   ["SeriesInstanceUID", "Modality", "SeriesDescription", "SeriesNumber"],
    "image":    ["SOPInstanceUID", "InstanceNumber"],
    "worklist": ["PatientID", "PatientName", "AccessionNumber",
                 "RequestedProcedureDescription", "Modality"],
}


def _print_results(results, level: str) -> None:
    if not results:
        logger.LOG.info("No matches found.")
        return
    cols = _COLS.get(level, ["PatientID", "StudyInstanceUID"])
    rows = [[str(getattr(ds, c, "") or "") for c in cols] for ds in results]
    if _HAS_TABULATE:
        print(tabulate(rows, headers=cols, tablefmt="simple"))
    else:
        print("\t".join(cols))
        for row in rows:
            print("\t".join(row))


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomtools find",
        add_help=True,
        description="DICOM C-FIND SCU  —  query a PACS or modality worklist",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="[CALLED_AET@]host[:port]")

    qry = parser.add_argument_group("query options")
    qry.add_argument("-l", "--level", default="study",
                     choices=["patient", "study", "series", "image", "worklist"],
                     help="query/retrieve level (default: study)")
    qry.add_argument("-q", "--query", action="append", default=[], metavar="KEY=VALUE",
                     help="filter attribute, e.g. -q PatientID=12345  (repeatable)")

    conn = parser.add_argument_group("connection options")
    conn.add_argument("-aec", "--calling-aet", default="DICOMTOOLS", metavar="AET")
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

    filters: dict[str, str] = {}
    for item in options.query:
        if "=" not in item:
            logger.LOG.error(f"Bad filter '{item}' — use KEY=VALUE")
            sys.exit(1)
        k, _, v = item.partition("=")
        filters[k.strip()] = v.strip()

    logger.LOG.info(f"Target  : {target}")
    logger.LOG.info(f"Level   : {options.level}  timeout={options.timeout}s")
    if filters:
        logger.LOG.info(f"Filters : {filters}")

    results = c_find(target, level=options.level, filters=filters, timeout=options.timeout)
    _print_results(results, options.level)
    sys.exit(0)
