"""
fuzz — C-STORE fuzzer.
  python -m dicomtools fuzz

Sends malformed/edge-case DICOM datasets via C-STORE and logs the response.
Interesting findings:
  None status   → server dropped the connection (potential crash/assertion)
  Non-0x0000    → server returned an error code
  0x0000        → server accepted malformed data (permissive parsing)
"""
import argparse
import csv
import fnmatch
import json
import sys
import time
from typing import NamedTuple

import dicomtools.logger as logger
from dicomtools.version         import BANNER
from dicomtools.target          import parse_target, DicomTarget
from dicomtools.pentest.fuzzer  import generate_fuzz_cases

try:
    from tabulate import tabulate
    _HAS_TABULATE = True
except ImportError:
    _HAS_TABULATE = False


class FuzzResult(NamedTuple):
    label:      str
    status:     int | None    # None = dropped / exception
    elapsed_ms: float
    note:       str           # extra info (exception message, mutation error, etc.)


def _send_one(target: DicomTarget, ds, timeout: int) -> FuzzResult:
    """Open a fresh association, send one fuzz dataset, return result."""
    import pynetdicom
    from pynetdicom import AE, AllStoragePresentationContexts

    label    = getattr(ds, "_fuzz_label",          "unknown")
    mut_err  = getattr(ds, "_fuzz_mutation_error", "")

    ae = AE(ae_title=target.calling_aet)
    ae.requested_contexts = AllStoragePresentationContexts
    ae.acse_timeout       = timeout
    ae.network_timeout    = timeout

    t0 = time.perf_counter()
    try:
        assoc = ae.associate(target.host, target.port, ae_title=target.called_aet)
        if not assoc.is_established:
            return FuzzResult(label, None, (time.perf_counter() - t0) * 1000,
                              "association rejected" + (f"; mutation: {mut_err}" if mut_err else ""))

        status_ds = assoc.send_c_store(ds)
        elapsed   = (time.perf_counter() - t0) * 1000

        try:
            assoc.release()
        except Exception:
            pass

        if status_ds is None:
            return FuzzResult(label, None, elapsed, "no status returned")

        code = status_ds.Status
        note = mut_err or ""
        return FuzzResult(label, code, elapsed, note)

    except Exception as exc:
        elapsed = (time.perf_counter() - t0) * 1000
        return FuzzResult(label, None, elapsed, str(exc)[:120])


def _classify(result: FuzzResult) -> str:
    if result.status is None:
        return "DROP"
    if result.status == 0x0000:
        return "OK"
    return f"ERR 0x{result.status:04X}"


def _print_results(results: list[FuzzResult], fmt: str, out_file: str | None) -> None:
    rows = [
        [r.label, _classify(r), f"{r.elapsed_ms:.1f}", r.note[:60]]
        for r in results
    ]
    headers = ["Case", "Result", "ms", "Note"]

    if fmt == "json":
        text = json.dumps([
            {"label": r.label, "status": r.status, "ms": r.elapsed_ms, "note": r.note}
            for r in results
        ], indent=2)
    elif fmt == "csv":
        import io
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        w.writerows(rows)
        text = buf.getvalue()
    else:
        if _HAS_TABULATE:
            text = tabulate(rows, headers=headers, tablefmt="simple")
        else:
            text = "\t".join(headers) + "\n"
            text += "\n".join("\t".join(str(c) for c in r) for r in rows)

    if out_file:
        from pathlib import Path
        Path(out_file).write_text(text)
        logger.LOG.info(f"Results written to {out_file}")
    else:
        print(text)


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomtools fuzz",
        add_help=True,
        description=(
            "Send malformed DICOM datasets via C-STORE to test server robustness.\n\n"
            "A connection DROP (None status) may indicate a server crash.\n"
            "A non-0x0000 status means the server rejected the malformed data.\n"
            "A 0x0000 (accepted) on a malformed case means permissive parsing."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="[CALLED_AET@]host[:port]")

    fuzz_grp = parser.add_argument_group("fuzz options")
    fuzz_grp.add_argument("--cases", metavar="PATTERN,...",
                          help="run only matching case labels (glob, e.g. 'sqli_*,null_*')")
    fuzz_grp.add_argument("--repeat", type=int, default=1, metavar="N",
                          help="send each case N times (default: 1)")
    fuzz_grp.add_argument("--delay",  type=float, default=0.1, metavar="SECS",
                          help="delay between cases in seconds (default: 0.1)")
    fuzz_grp.add_argument("--list",   action="store_true",
                          help="list all fuzz case labels and exit")

    out = parser.add_argument_group("output")
    out.add_argument("--format", choices=["table", "csv", "json"], default="table")
    out.add_argument("-o", "--output", metavar="FILE",
                     help="write results to FILE (default: stdout)")

    conn = parser.add_argument_group("connection options")
    conn.add_argument("-aec", "--calling-aet", default="DICOMTOOLS", metavar="AET")
    conn.add_argument("-t",   "--timeout",     type=int, default=10,  metavar="SECS")

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    all_cases = generate_fuzz_cases()

    if options.list:
        for ds in all_cases:
            print(ds._fuzz_label)
        sys.exit(0)

    # Filter by label patterns
    if options.cases:
        patterns = [p.strip() for p in options.cases.split(",")]
        all_cases = [
            ds for ds in all_cases
            if any(fnmatch.fnmatch(ds._fuzz_label, p) for p in patterns)
        ]
        if not all_cases:
            logger.LOG.error(f"No cases matched pattern(s): {options.cases}")
            sys.exit(1)

    try:
        target = parse_target(options.target, calling_aet=options.calling_aet)
    except ValueError as exc:
        logger.LOG.error(str(exc))
        sys.exit(1)

    total = len(all_cases) * options.repeat
    logger.LOG.info(f"Target   : {target}")
    logger.LOG.info(
        f"Cases    : {len(all_cases)}"
        + (f"  (filtered: {options.cases!r})" if options.cases else "  (all)")
        + f"  × repeat={options.repeat}"
        f"  = {total} sends"
    )
    logger.LOG.info(f"Timing   : delay={options.delay}s  timeout={options.timeout}s")
    logger.LOG.info(
        f"Output   : {options.format}"
        + (f"  -> {options.output}" if options.output else "  -> stdout")
    )

    results: list[FuzzResult] = []
    drops = errors = accepts = 0
    n = 0

    for ds in all_cases:
        for _ in range(options.repeat):
            n += 1
            label = ds._fuzz_label
            logger.LOG.info(f"[{n}/{total}] {label}")

            result = _send_one(target, ds, options.timeout)
            results.append(result)

            cls = _classify(result)
            if result.status is None:
                drops += 1
                logger.LOG.warning(f"          -> DROP  {result.note}")
            elif result.status != 0x0000:
                errors += 1
                logger.LOG.warning(f"          -> {cls}  {result.note}")
            else:
                accepts += 1
                logger.LOG.info(f"          -> {cls}")

            if options.delay > 0:
                time.sleep(options.delay)

    logger.LOG.success(  # type: ignore[attr-defined]
        f"Done  accepts={accepts}  errors={errors}  drops={drops}"
    )
    if drops > 0:
        logger.LOG.warning(
            f"{drops} connection drop(s) detected — investigate server stability"
        )

    _print_results(results, options.format, options.output)
    sys.exit(0 if drops == 0 else 1)
