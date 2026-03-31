"""
aetbrute — AE title brute-force.
  python -m dicomrecon aetbrute

Two modes
---------
  called  : find which called AE titles the server responds to
            (discover what names the server is registered under)
  calling : find which calling AE titles the server accepts
            (bypass AET-based whitelist by guessing our own identity)
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import dicomrecon.logger as logger
from dicomrecon.version            import BANNER
from dicomrecon.target             import parse_target
from dicomrecon.pentest.scanner    import _c_echo_silent
from dicomrecon.pentest.wordlists  import VENDOR_AETS

try:
    from tabulate import tabulate
    _HAS_TABULATE = True
except ImportError:
    _HAS_TABULATE = False


def _brute(
    host: str,
    port: int,
    fixed_called: str,
    fixed_calling: str,
    wordlist: list[str],
    mode: str,
    timeout: float,
    workers: int,
) -> list[tuple[str, float]]:
    """
    Probe host:port with each AET from wordlist.
    mode="called"  → vary called_aet,  fix calling_aet = fixed_calling
    mode="calling" → vary calling_aet, fix called_aet  = fixed_called
    Returns list of (aet, elapsed_ms) for successful probes.
    """
    hits: list[tuple[str, float]] = []
    total = len(wordlist)
    done  = 0

    def _probe(candidate: str) -> tuple[str, float | None]:
        if mode == "called":
            ms = _c_echo_silent(host, port, candidate, fixed_calling, timeout)
        else:
            ms = _c_echo_silent(host, port, fixed_called, candidate, timeout)
        return candidate, ms

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_probe, aet): aet for aet in wordlist}
        for future in as_completed(futures):
            done += 1
            pct = done * 100 // total
            bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
            print(f"\r[*] [{bar}] {done}/{total}", end="", flush=True, file=sys.stderr)

            aet, ms = future.result()
            if ms is not None:
                hits.append((aet, ms))
                logger.LOG.success(  # type: ignore[attr-defined]
                    f"\n    [HIT] {mode}={aet!r:20s}  RTT={ms:.1f}ms"
                )

    print("", file=sys.stderr)
    return sorted(hits, key=lambda x: x[1])


def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomrecon aetbrute",
        add_help=True,
        description=(
            "Brute-force DICOM AE title acceptance.\n\n"
            "  called  mode: finds which called AETs the server responds to\n"
            "  calling mode: finds which calling AETs the server whitelists\n\n"
            "DICOM has no lockout mechanism — AET 'authentication' can be\n"
            "exhausted in seconds."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("target", help="[CALLED_AET@]host[:port]")

    mode_grp = parser.add_argument_group("mode")
    mode_grp.add_argument(
        "-m", "--mode",
        choices=["called", "calling"],
        default="called",
        help=(
            "called : vary the called AE title (default)\n"
            "calling: vary the calling AE title"
        ),
    )

    wl_grp = parser.add_argument_group("wordlist")
    wl_grp.add_argument(
        "-w", "--wordlist",
        metavar="FILE",
        help="file with one AET per line (default: built-in vendor list)",
    )
    wl_grp.add_argument(
        "--extra",
        metavar="AET,...",
        help="comma-separated AETs to append to the wordlist",
    )

    conn = parser.add_argument_group("connection options")
    conn.add_argument("-aec", "--calling-aet", default="DICOMRECON", metavar="AET",
                      help="calling AET used for probes (default: DICOMRECON)")
    conn.add_argument("-t",   "--timeout",     type=float, default=2.0, metavar="SECS")
    conn.add_argument("--workers",             type=int,   default=32,  metavar="N")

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

    # Build wordlist
    if options.wordlist:
        p = Path(options.wordlist)
        if not p.exists():
            logger.LOG.error(f"Wordlist file not found: {p}")
            sys.exit(1)
        wordlist = [line.strip() for line in p.read_text().splitlines() if line.strip()]
    else:
        wordlist = list(VENDOR_AETS)

    if options.extra:
        wordlist += [a.strip() for a in options.extra.split(",")]

    logger.LOG.info(f"Target   : {target.host}:{target.port}")
    logger.LOG.info(f"Mode     : {options.mode}")
    logger.LOG.info(f"Wordlist : {len(wordlist)} AETs" + (" (custom)" if options.wordlist else " (built-in)"))
    if options.mode == "calling":
        logger.LOG.info(f"Fixed called AET  : {target.called_aet}")
    else:
        logger.LOG.info(f"Fixed calling AET : {target.calling_aet}")
    logger.LOG.info(f"Timeout  : {options.timeout}s  workers={options.workers}")

    hits = _brute(
        host           = target.host,
        port           = target.port,
        fixed_called   = target.called_aet,
        fixed_calling  = target.calling_aet,
        wordlist       = wordlist,
        mode           = options.mode,
        timeout        = options.timeout,
        workers        = options.workers,
    )

    if not hits:
        logger.LOG.warning(f"No {options.mode} AETs accepted by {target.host}:{target.port}")
        sys.exit(1)

    label = "Called AET" if options.mode == "called" else "Calling AET"
    rows  = [[aet, f"{ms:.1f}"] for aet, ms in hits]
    if _HAS_TABULATE:
        print(tabulate(rows, headers=[label, "RTT (ms)"], tablefmt="simple"))
    else:
        print(f"{label:<24} RTT (ms)")
        for aet, ms_str in rows:
            print(f"{aet:<24} {ms_str}")

    sys.exit(0)
