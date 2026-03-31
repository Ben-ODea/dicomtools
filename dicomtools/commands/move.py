"""C-MOVE SCU — python -m dicomtools move"""
import argparse
import sys

import dicomtools.logger as logger
from dicomtools.version  import BANNER
from dicomtools.target   import parse_target
from dicomtools.scu.move import c_move


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomtools move",
        add_help=True,
        description="DICOM C-MOVE SCU  —  request a PACS to push instances to a destination AE",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target",          help="[CALLED_AET@]host[:port]")
    parser.add_argument("destination_aet", help="AE title to receive the images")

    qry = parser.add_argument_group("query options")
    qry.add_argument("-l", "--level", default="study", choices=["patient", "study"],
                     help="query/retrieve level (default: study)")
    qry.add_argument("-q", "--query", action="append", default=[], metavar="KEY=VALUE",
                     help="filter attribute (repeatable)")

    conn = parser.add_argument_group("connection options")
    conn.add_argument("-aec", "--calling-aet", default="DICOMTOOLS", metavar="AET")
    conn.add_argument("-t",   "--timeout",     type=int, default=60,  metavar="SECS")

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
    logger.LOG.info(f"Dest AET: {options.destination_aet}")
    logger.LOG.info(f"Level   : {options.level}  timeout={options.timeout}s")
    if filters:
        logger.LOG.info(f"Filters : {filters}")

    _, failed, _ = c_move(
        target,
        destination_aet=options.destination_aet,
        level=options.level,
        filters=filters,
        timeout=options.timeout,
    )
    sys.exit(0 if failed == 0 else 1)
