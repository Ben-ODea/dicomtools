"""C-GET SCU — python -m dicomtools get"""
import argparse
import sys

import dicomtools.logger as logger
from dicomtools.version import BANNER
from dicomtools.target  import parse_target
from dicomtools.scu.get import c_get


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomtools get",
        add_help=True,
        description="DICOM C-GET SCU  —  retrieve instances directly from a PACS",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="[CALLED_AET@]host[:port]")

    qry = parser.add_argument_group("query options")
    qry.add_argument("-l", "--level", default="study", choices=["patient", "study"],
                     help="query/retrieve level (default: study)")
    qry.add_argument("-q", "--query", action="append", default=[], metavar="KEY=VALUE",
                     help="filter attribute (repeatable)")

    conn = parser.add_argument_group("connection options")
    conn.add_argument("-aec", "--calling-aet", default="DICOMTOOLS", metavar="AET")
    conn.add_argument("-t",   "--timeout",     type=int, default=60,  metavar="SECS")
    conn.add_argument("-o",   "--output-dir",  default="./retrieved", metavar="DIR",
                      help="directory to write received files (default: ./retrieved)")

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

    from pathlib import Path
    logger.LOG.info(f"Target  : {target}")
    logger.LOG.info(f"Level   : {options.level}  timeout={options.timeout}s")
    logger.LOG.info(f"Output  : {Path(options.output_dir).resolve()}")
    if filters:
        logger.LOG.info(f"Filters : {filters}")

    _, fail = c_get(
        target,
        level=options.level,
        filters=filters,
        output_dir=options.output_dir,
        timeout=options.timeout,
    )
    sys.exit(0 if fail == 0 else 1)
