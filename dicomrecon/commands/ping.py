"""C-ECHO verification — python -m dicomrecon ping"""
import argparse
import sys
import time

import dicomrecon.logger as logger
from dicomrecon.version  import BANNER
from dicomrecon.target   import parse_target
from dicomrecon.scu.echo import c_echo


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomrecon ping",
        add_help=True,
        description="DICOM C-ECHO  —  verify connectivity with an AE",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="[CALLED_AET@]host[:port]  (default port 104)")

    conn = parser.add_argument_group("connection options")
    conn.add_argument("-aec", "--calling-aet", default="DICOMRECON", metavar="AET",
                      help="calling AE title (default: DICOMRECON)")
    conn.add_argument("-n", "--count",   type=int, default=1,  metavar="N",
                      help="number of C-ECHO requests (default: 1)")
    conn.add_argument("-t", "--timeout", type=int, default=30, metavar="SECS",
                      help="network timeout in seconds (default: 30)")

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true", help="add timestamps")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    try:
        target = parse_target(options.target, calling_aet=options.calling_aet)
    except ValueError as exc:
        logger.LOG.error(str(exc))
        sys.exit(1)

    logger.LOG.info(f"Target  : {target}")
    logger.LOG.info(
        f"Timeout : {options.timeout}s"
        + (f"  count={options.count}" if options.count != 1 else "")
    )

    success = total = 0
    for i in range(options.count):
        if options.count > 1:
            logger.LOG.info(f"--- echo {i + 1}/{options.count} ---")
        if c_echo(target, timeout=options.timeout):
            success += 1
        total += 1
        if i < options.count - 1:
            time.sleep(1)

    if options.count > 1:
        logger.LOG.info(f"Result: {success}/{total} succeeded")

    sys.exit(0 if success == total else 1)
