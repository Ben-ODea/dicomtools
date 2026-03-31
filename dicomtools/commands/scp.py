"""DICOM SCP server — python -m dicomtools scp"""
import argparse
import sys
from pathlib import Path

import dicomtools.logger as logger
from dicomtools.version    import BANNER
from dicomtools.scp.server import DicomSCP


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomtools scp",
        add_help=True,
        description=(
            "DICOM SCP server  —  "
            "C-ECHO / C-STORE / C-FIND / C-MOVE / C-GET / Worklist"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    bind = parser.add_argument_group("binding")
    bind.add_argument("-aet", "--ae-title", default="DICOMTOOLS", metavar="AET",
                      help="AE title of this SCP (default: DICOMTOOLS)")
    bind.add_argument("-p",  "--port",      type=int, default=11112, metavar="PORT",
                      help="TCP port to listen on (default: 11112)")
    bind.add_argument("-H",  "--host",      default="0.0.0.0", metavar="HOST",
                      help="bind address (default: 0.0.0.0)")

    svc = parser.add_argument_group("service toggles")
    svc.add_argument("--no-echo",  action="store_true", help="disable C-ECHO")
    svc.add_argument("--no-store", action="store_true", help="disable C-STORE")
    svc.add_argument("--no-find",  action="store_true", help="disable C-FIND")
    svc.add_argument("--no-move",  action="store_true", help="disable C-MOVE")
    svc.add_argument("--no-get",   action="store_true", help="disable C-GET")
    svc.add_argument("--worklist", metavar="FILE",
                     help="enable Modality Worklist SCP from JSON or .dcm file")

    sto = parser.add_argument_group("storage options")
    sto.add_argument("--store-dir",  default="./received", metavar="DIR",
                     help="directory for received DICOM files (default: ./received)")
    sto.add_argument("--no-save",    action="store_true",
                     help="don't write received files to disk (memory-only index)")
    sto.add_argument("--index-dir",  metavar="DIR",
                     help="pre-populate Q/R index from a directory of DICOM files")

    aet = parser.add_argument_group("AE mapping (for C-MOVE)")
    aet.add_argument("--aet-map", action="append", default=[], metavar="AET:HOST:PORT",
                     help="register a known AE for C-MOVE forwarding (repeatable)")

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true", help="timestamps in log")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    server = DicomSCP(
        ae_title=options.ae_title.upper(),
        host=options.host,
        port=options.port,
    )
    server.enable_echo  = not options.no_echo
    server.enable_store = not options.no_store
    server.enable_find  = not options.no_find
    server.enable_move  = not options.no_move
    server.enable_get   = not options.no_get
    server.save_files   = not options.no_save
    server.store_dir    = Path(options.store_dir)

    if options.worklist:
        server.enable_worklist = True
        try:
            server.load_worklist(options.worklist)
        except FileNotFoundError as exc:
            logger.LOG.error(str(exc))
            sys.exit(1)

    if options.index_dir:
        server.index_dir(options.index_dir)

    for mapping in options.aet_map:
        parts = mapping.split(":")
        if len(parts) != 3:
            logger.LOG.error(f"Bad --aet-map value '{mapping}' — use AET:HOST:PORT")
            sys.exit(1)
        aet_name, host, port_str = parts
        server.known_aets[aet_name.upper()] = (host, int(port_str))
        logger.LOG.info(f"AE map: {aet_name.upper()} -> {host}:{port_str}")

    if options.index_dir:
        logger.LOG.info(f"Index    : {Path(options.index_dir).resolve()}")
    if server.known_aets:
        for aet_name, (h, p) in server.known_aets.items():
            logger.LOG.info(f"AE map   : {aet_name} -> {h}:{p}")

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
