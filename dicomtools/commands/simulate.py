"""
simulate — Rogue DICOM SCP pre-loaded with synthetic patient data.
  python -m dicomtools simulate

Useful for:
  - Testing device behaviour against a controlled PACS
  - Observing what queries a device sends (recon logging)
  - Verifying C-FIND / C-GET / worklist flows without a real PACS
"""
import argparse
import sys
from pathlib import Path

import dicomtools.logger as logger
from dicomtools.version    import BANNER
from dicomtools.scp.server import DicomSCP


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomtools simulate",
        add_help=True,
        description=(
            "Rogue DICOM SCP pre-loaded with synthetic patient data.\n\n"
            "Responds to C-ECHO, C-FIND, C-GET, C-MOVE and C-STORE.\n"
            "All client queries are logged with IP, AET, and query content."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    bind = parser.add_argument_group("binding")
    bind.add_argument("-aet", "--ae-title", default="DCMSERVER", metavar="AET",
                      help="AE title of this server (default: DCMSERVER)")
    bind.add_argument("-p",   "--port",     type=int, default=11112, metavar="PORT",
                      help="TCP port to listen on (default: 11112)")
    bind.add_argument("-H",   "--host",     default="0.0.0.0",      metavar="HOST",
                      help="bind address (default: 0.0.0.0)")

    data = parser.add_argument_group("synthetic dataset")
    data.add_argument("--patients",   type=int, default=10,         metavar="N",
                      help="number of synthetic patients (default: 10)")
    data.add_argument("--modalities", default="US,CT,MR",           metavar="MOD,...",
                      help="comma-separated modalities (default: US,CT,MR)")
    data.add_argument("--studies",    type=int, default=2,          metavar="N",
                      help="studies per patient (default: 2)")
    data.add_argument("--series",     type=int, default=2,          metavar="N",
                      help="series per study (default: 2)")
    data.add_argument("--instances",  type=int, default=3,          metavar="N",
                      help="instances per series (default: 3)")
    data.add_argument("--worklist",   action="store_true",
                      help="also serve synthetic modality worklist items")
    data.add_argument("--seed",       type=int, default=42,         metavar="N",
                      help="RNG seed for reproducible data (default: 42)")

    svc = parser.add_argument_group("service options")
    svc.add_argument("--no-store",  action="store_true", help="disable C-STORE reception")
    svc.add_argument("--no-save",   action="store_true", help="don't write received files")
    svc.add_argument("--store-dir", default="./received",           metavar="DIR",
                     help="directory for received files (default: ./received)")
    svc.add_argument("--aet-map",   action="append", default=[],    metavar="AET:HOST:PORT",
                     help="register known AE for C-MOVE forwarding (repeatable)")

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    from dicomtools.pentest.generator import generate_dataset, make_worklist

    modalities = [m.strip().upper() for m in options.modalities.split(",")]

    total_instances = (
        options.patients
        * options.studies
        * options.series
        * options.instances
    )
    logger.LOG.info(
        f"Generating {options.patients} patient(s)"
        f" × {options.studies} study"
        f" × {options.series} series"
        f" × {options.instances} instance"
        f" = {total_instances} total ..."
    )

    instances = generate_dataset(
        n_patients           = options.patients,
        modalities           = modalities,
        studies_per_patient  = options.studies,
        series_per_study     = options.series,
        instances_per_series = options.instances,
        seed                 = options.seed,
    )
    logger.LOG.success(  # type: ignore[attr-defined]
        f"Dataset ready  {len(instances)} instance(s)"
        f"  patients={options.patients}"
        f"  modalities={','.join(modalities)}"
    )
    logger.LOG.info(
        f"Dataset  : {options.patients} patient(s)"
        f"  × {options.studies} study"
        f"  × {options.series} series"
        f"  × {options.instances} instance"
        f"  seed={options.seed}"
    )

    server = DicomSCP(
        ae_title = options.ae_title.upper(),
        host     = options.host,
        port     = options.port,
    )
    server.enable_store    = not options.no_store
    server.save_files      = not options.no_save
    server.store_dir       = Path(options.store_dir)
    server.enable_worklist = options.worklist

    # Pre-populate the Q/R index with generated instances
    for ds in instances:
        server._index[str(ds.SOPInstanceUID)] = ds

    if options.worklist:
        server.worklist = make_worklist(options.patients, modalities, seed=options.seed)
        logger.LOG.info(f"Worklist  : {len(server.worklist)} item(s) loaded")

    for mapping in options.aet_map:
        parts = mapping.split(":")
        if len(parts) != 3:
            logger.LOG.error(f"Bad --aet-map '{mapping}' — use AET:HOST:PORT")
            sys.exit(1)
        aet_name, host, port_str = parts
        server.known_aets[aet_name.upper()] = (host, int(port_str))
        logger.LOG.info(f"AE map    : {aet_name.upper()} -> {host}:{port_str}")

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
