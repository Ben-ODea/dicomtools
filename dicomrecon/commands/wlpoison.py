"""
wlpoison — Malicious Modality Worklist SCP.
  python -m dicomrecon wlpoison

Serves a mix of normal and poisoned worklist items.
Poisoned items contain injection payloads in DICOM string fields.
"""
import argparse
import random
import sys
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from pydicom.uid import generate_uid

import dicomrecon.logger as logger
from dicomrecon.version       import BANNER
from dicomrecon.scp.server    import DicomSCP
from dicomrecon.pentest.wordlists import FUZZ_SQLI, FUZZ_LONG, FUZZ_FORMAT

_CATEGORIES = {
    "sqli":   FUZZ_SQLI,
    "long":   FUZZ_LONG,
    "format": FUZZ_FORMAT,
    "all":    FUZZ_SQLI + FUZZ_LONG + FUZZ_FORMAT,
}

_POISON_FIELDS = [
    "PatientName",
    "PatientID",
    "AccessionNumber",
    "RequestedProcedureDescription",
    "RequestedProcedureID",
    "ReferringPhysicianName",
]

# Normal-looking base values for non-poisoned fields
_NORMAL_TEMPLATES = [
    {"PatientName": "SMITH^JOHN",    "PatientID": "PT001", "Modality": "US"},
    {"PatientName": "DOE^JANE",      "PatientID": "PT002", "Modality": "CT"},
    {"PatientName": "JONES^ROBERT",  "PatientID": "PT003", "Modality": "MR"},
    {"PatientName": "BROWN^MARY",    "PatientID": "PT004", "Modality": "US"},
    {"PatientName": "WILSON^DAVID",  "PatientID": "PT005", "Modality": "DX"},
]


def _make_normal_item(index: int, modality: str) -> Dataset:
    tmpl = _NORMAL_TEMPLATES[index % len(_NORMAL_TEMPLATES)]
    ds = Dataset()
    ds.PatientName               = tmpl["PatientName"]
    ds.PatientID                 = tmpl["PatientID"]
    ds.PatientBirthDate          = "19800101"
    ds.PatientSex                = "M"
    ds.AccessionNumber           = f"WL{index:06d}"
    ds.RequestedProcedureID      = f"PROC{index:04d}"
    ds.RequestedProcedureDescription = f"{modality} Examination"
    ds.StudyInstanceUID          = generate_uid()
    ds.ReferringPhysicianName    = "PHYSICIAN^DR"

    step = Dataset()
    step.ScheduledStationAETitle            = "DICOMRECON"
    step.ScheduledProcedureStepStartDate    = "20260101"
    step.ScheduledProcedureStepStartTime    = "090000"
    step.Modality                           = modality
    step.ScheduledPerformingPhysicianName   = "PHYSICIAN^DR"
    step.ScheduledProcedureStepDescription  = f"{modality} Exam"
    step.ScheduledProcedureStepID           = f"STEP{index:04d}"
    step.ScheduledStationName               = "STATION1"
    ds.ScheduledProcedureStepSequence = Sequence([step])

    return ds


def _make_poisoned_item(
    index:   int,
    payload: str,
    fields:  list[str],
    modality: str,
) -> Dataset:
    ds = _make_normal_item(index, modality)
    # Inject payload into the target fields
    for field in fields:
        if field == "PatientName":
            ds.PatientName = payload
        elif field == "PatientID":
            ds.PatientID = payload[:64]  # PatientID has LO VR (max 64 chars)
        elif field == "AccessionNumber":
            ds.AccessionNumber = payload[:16]  # SH VR
        elif field == "RequestedProcedureDescription":
            ds.RequestedProcedureDescription = payload
        elif field == "RequestedProcedureID":
            ds.RequestedProcedureID = payload[:16]
        elif field == "ReferringPhysicianName":
            ds.ReferringPhysicianName = payload
        # Also inject into the step sequence
        if ds.ScheduledProcedureStepSequence:
            step = ds.ScheduledProcedureStepSequence[0]
            step.ScheduledProcedureStepDescription = payload

    ds._is_poisoned = True
    ds._payload_preview = repr(payload[:60])
    return ds


def _build_worklist(
    n_total:  int,
    ratio:    float,
    payloads: list[str],
    fields:   list[str],
    modality: str,
    seed:     int,
) -> list[Dataset]:
    rng = random.Random(seed)
    items: list[Dataset] = []
    n_poison = max(1, int(n_total * ratio))
    n_normal = n_total - n_poison

    for i in range(n_normal):
        items.append(_make_normal_item(i, modality))

    for i in range(n_poison):
        payload = payloads[i % len(payloads)]
        items.append(_make_poisoned_item(n_normal + i, payload, fields, modality))

    rng.shuffle(items)
    return items


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomrecon wlpoison",
        add_help=True,
        description=(
            "Malicious Modality Worklist SCP.\n\n"
            "Serves a mix of normal and poisoned worklist items to test whether\n"
            "connected devices sanitise worklist data before use (logging, DB, UI)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    bind = parser.add_argument_group("binding")
    bind.add_argument("-aet", "--ae-title", default="WORKLIST", metavar="AET")
    bind.add_argument("-p",   "--port",     type=int, default=11112, metavar="PORT")
    bind.add_argument("-H",   "--host",     default="0.0.0.0",      metavar="HOST")

    poison = parser.add_argument_group("poison options")
    poison.add_argument("--count",    type=int,   default=20, metavar="N",
                        help="total worklist items (default: 20)")
    poison.add_argument("--ratio",    type=float, default=0.5, metavar="FLOAT",
                        help="fraction of items that are poisoned, 0.0–1.0 (default: 0.5)")
    poison.add_argument("--fields",
                        default="PatientName,AccessionNumber,RequestedProcedureDescription",
                        metavar="FIELDS",
                        help="comma-separated DICOM fields to inject into")
    poison.add_argument("--category", choices=["sqli", "long", "format", "all"],
                        default="all", help="payload category (default: all)")
    poison.add_argument("--modality", default="US", metavar="MOD",
                        help="modality for worklist items (default: US)")
    poison.add_argument("--seed",     type=int, default=42)

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    if not 0.0 <= options.ratio <= 1.0:
        logger.LOG.error("--ratio must be between 0.0 and 1.0")
        sys.exit(1)

    payloads  = _CATEGORIES[options.category]
    fields    = [f.strip() for f in options.fields.split(",")]
    n_poison  = max(1, int(options.count * options.ratio))

    worklist = _build_worklist(
        n_total  = options.count,
        ratio    = options.ratio,
        payloads = payloads,
        fields   = fields,
        modality = options.modality.upper(),
        seed     = options.seed,
    )

    logger.LOG.info(f"AE Title  : {options.ae_title.upper()}")
    logger.LOG.info(f"Listen    : {options.host}:{options.port}")
    logger.LOG.info(f"Services  : WORKLIST only")
    logger.LOG.info(
        f"Worklist  : {len(worklist)} item(s)"
        f"  normal={len(worklist) - n_poison}  poisoned={n_poison}"
        f"  ratio={options.ratio:.0%}"
    )
    logger.LOG.warning(
        f"Poison    : category={options.category}"
        f"  fields={options.fields}"
        f"  seed={options.seed}"
    )
    logger.LOG.info(f"Payload examples:")
    for p in payloads[:3]:
        logger.LOG.info(f"  {repr(p[:80])}")

    server = DicomSCP(
        ae_title = options.ae_title.upper(),
        host     = options.host,
        port     = options.port,
    )
    server.enable_store    = False
    server.enable_move     = False
    server.enable_get      = False
    server.enable_find     = False   # Q/R disabled; worklist only
    server.enable_worklist = True
    server.save_files      = False
    server.worklist        = worklist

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
