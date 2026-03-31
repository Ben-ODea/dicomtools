"""
dump — Hierarchical C-FIND tree walker.
  python -m dicomtools dump

Walks Patient → Study → Series → (optional) Instance levels,
collecting all metadata without retrieving pixel data.
"""
import argparse
import csv
import json
import sys
from io import StringIO
from typing import Any

import dicomtools.logger as logger
from dicomtools.version  import BANNER
from dicomtools.target   import parse_target, DicomTarget
from dicomtools.scu.find import c_find

try:
    from tabulate import tabulate
    _HAS_TABULATE = True
except ImportError:
    _HAS_TABULATE = False

_COLS = {
    "study": [
        "PatientID", "PatientName", "PatientBirthDate",
        "StudyDate", "Modality", "StudyDescription",
        "AccessionNumber", "StudyInstanceUID",
    ],
    "series": [
        "PatientID", "PatientName",
        "StudyDate", "StudyInstanceUID",
        "SeriesInstanceUID", "SeriesNumber", "Modality", "SeriesDescription",
    ],
    "instance": [
        "PatientID", "StudyInstanceUID", "SeriesInstanceUID",
        "SOPInstanceUID", "InstanceNumber", "Modality",
    ],
}


def _safe(ds, keyword: str) -> str:
    return str(getattr(ds, keyword, "") or "")


# ── tree walk ─────────────────────────────────────────────────────────────────

def _dump_tree(
    target:          DicomTarget,
    depth:           str,
    timeout:         int,
    patient_filter:  str,
    modality_filter: str,
    date_filter:     str,
    max_per_level:   int,
) -> list[dict[str, Any]]:
    """Walk C-FIND hierarchy and return flat list of row dicts."""

    def _cap(items: list) -> list:
        return items[:max_per_level] if max_per_level > 0 else items

    rows: list[dict[str, Any]] = []

    # ── patients ──────────────────────────────────────────────────────────────
    patient_filters: dict[str, str] = {}
    if patient_filter:
        patient_filters["PatientName"] = patient_filter

    patients = _cap(c_find(target, level="patient", filters=patient_filters,
                           timeout=timeout))
    logger.LOG.info(f"Patients : {len(patients)}")

    for pat in patients:
        pid  = _safe(pat, "PatientID")
        name = _safe(pat, "PatientName")

        # ── studies ───────────────────────────────────────────────────────────
        study_filters: dict[str, str] = {"PatientID": pid}
        if modality_filter:
            study_filters["ModalitiesInStudy"] = modality_filter
        if date_filter:
            study_filters["StudyDate"] = date_filter

        studies = _cap(c_find(target, level="study", filters=study_filters,
                              timeout=timeout))

        if depth == "study":
            for st in studies:
                row = {
                    "PatientID":        pid,
                    "PatientName":      name,
                    "PatientBirthDate": _safe(pat, "PatientBirthDate"),
                    "StudyDate":        _safe(st,  "StudyDate"),
                    "Modality":         _safe(st,  "Modality"),
                    "StudyDescription": _safe(st,  "StudyDescription"),
                    "AccessionNumber":  _safe(st,  "AccessionNumber"),
                    "StudyInstanceUID": _safe(st,  "StudyInstanceUID"),
                }
                rows.append(row)
            continue

        for st in studies:
            suid = _safe(st, "StudyInstanceUID")

            # ── series ────────────────────────────────────────────────────────
            series_list = _cap(c_find(target, level="series",
                                      filters={"StudyInstanceUID": suid},
                                      timeout=timeout))

            if depth == "series":
                for se in series_list:
                    rows.append({
                        "PatientID":        pid,
                        "PatientName":      name,
                        "StudyDate":        _safe(st, "StudyDate"),
                        "StudyInstanceUID": suid,
                        "SeriesInstanceUID": _safe(se, "SeriesInstanceUID"),
                        "SeriesNumber":     _safe(se, "SeriesNumber"),
                        "Modality":         _safe(se, "Modality"),
                        "SeriesDescription": _safe(se, "SeriesDescription"),
                    })
                continue

            for se in series_list:
                seuid = _safe(se, "SeriesInstanceUID")

                # ── instances ─────────────────────────────────────────────────
                insts = _cap(c_find(target, level="image",
                                    filters={"SeriesInstanceUID": seuid,
                                             "StudyInstanceUID":  suid},
                                    timeout=timeout))
                for inst in insts:
                    rows.append({
                        "PatientID":         pid,
                        "StudyInstanceUID":  suid,
                        "SeriesInstanceUID": seuid,
                        "SOPInstanceUID":    _safe(inst, "SOPInstanceUID"),
                        "InstanceNumber":    _safe(inst, "InstanceNumber"),
                        "Modality":         _safe(se,   "Modality"),
                    })

    n_studies = sum(1 for r in rows if "StudyInstanceUID" in r and
                    "SeriesInstanceUID" not in r) if depth == "study" else None
    logger.LOG.success(  # type: ignore[attr-defined]
        f"Collected {len(rows)} row(s)  depth={depth}"
    )
    return rows


# ── output ────────────────────────────────────────────────────────────────────

def _write(rows: list[dict], fmt: str, columns: list[str], out_file: str | None) -> None:
    if fmt == "json":
        text = json.dumps(rows, indent=2)
    elif fmt == "csv":
        buf = StringIO()
        w   = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
        text = buf.getvalue()
    else:
        tbl_rows = [[r.get(c, "") for c in columns] for r in rows]
        if _HAS_TABULATE:
            text = tabulate(tbl_rows, headers=columns, tablefmt="simple")
        else:
            text = "\t".join(columns) + "\n"
            text += "\n".join("\t".join(str(v) for v in row) for row in tbl_rows)

    if out_file:
        from pathlib import Path
        Path(out_file).write_text(text)
        logger.LOG.info(f"Output written to {out_file}")
    else:
        print(text)


# ── main ──────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomtools dump",
        add_help=True,
        description=(
            "Hierarchical C-FIND tree walk — enumerate PACS metadata without\n"
            "retrieving any pixel data.\n\n"
            "Tests whether a PACS returns patient data to unauthenticated queries."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="[CALLED_AET@]host[:port]")

    qry = parser.add_argument_group("query")
    qry.add_argument("--depth",         choices=["study", "series", "instance"],
                     default="series",  help="how deep to walk (default: series)")
    qry.add_argument("--patient",       metavar="PATTERN",
                     help="PatientName wildcard filter")
    qry.add_argument("--modality",      metavar="MOD,...",
                     help="modality filter")
    qry.add_argument("--date",          metavar="YYYYMMDD or YYYYMMDD-YYYYMMDD",
                     help="StudyDate filter")
    qry.add_argument("--max-per-level", type=int, default=0, metavar="N",
                     help="cap items per level (0=unlimited)")

    out = parser.add_argument_group("output")
    out.add_argument("--format",  choices=["table", "csv", "json"], default="table")
    out.add_argument("--columns", metavar="KEY,...",
                     help="override displayed columns (comma-separated DICOM keywords)")
    out.add_argument("-o", "--output", metavar="FILE",
                     help="write to FILE instead of stdout")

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

    columns = (
        [c.strip() for c in options.columns.split(",")]
        if options.columns
        else _COLS.get(options.depth, _COLS["study"])
    )

    logger.LOG.info(f"Target  : {target}")
    logger.LOG.info(
        f"Depth   : {options.depth}"
        f"  timeout={options.timeout}s"
        + (f"  max-per-level={options.max_per_level}" if options.max_per_level else "  max-per-level=unlimited")
    )
    if options.patient:
        logger.LOG.info(f"Filter  : PatientName={options.patient!r}")
    if options.modality:
        logger.LOG.info(f"Filter  : Modality={options.modality!r}")
    if options.date:
        logger.LOG.info(f"Filter  : StudyDate={options.date!r}")
    logger.LOG.info(
        f"Output  : {options.format}"
        + (f"  -> {options.output}" if options.output else "  -> stdout")
    )

    rows = _dump_tree(
        target          = target,
        depth           = options.depth,
        timeout         = options.timeout,
        patient_filter  = options.patient  or "",
        modality_filter = options.modality or "",
        date_filter     = options.date     or "",
        max_per_level   = options.max_per_level,
    )

    if not rows:
        logger.LOG.warning("No results returned.")
        sys.exit(0)

    _write(rows, options.format, columns, options.output)
    sys.exit(0)
