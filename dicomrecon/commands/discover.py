"""
discover — Scan network for DICOM services.
  python -m dicomrecon discover
"""
import argparse
import ipaddress
import sys
from typing import List, Tuple

import dicomrecon.logger as logger
from dicomrecon.version import BANNER

try:
    from tabulate import tabulate
    _HAS_TABULATE = True
except ImportError:
    _HAS_TABULATE = False


# ── target parsing ────────────────────────────────────────────────────────────

def _parse_targets(spec: str, ports: List[int]) -> List[Tuple[str, int]]:
    """
    Convert a network spec to a list of (host, port) pairs.

    Supported formats
    -----------------
      192.168.1.100            single host
      192.168.1.0/24           CIDR
      192.168.1.1-254          short range  (last octet)
      192.168.1.1-192.168.1.50 full range
    """
    hosts: List[str] = []
    spec = spec.strip()

    if "-" in spec and "/" not in spec:
        left, right = spec.split("-", 1)
        left  = left.strip()
        right = right.strip()
        start = ipaddress.ip_address(left)
        # Short form: 192.168.1.1-254  (only last octet given)
        if "." not in right:
            prefix = ".".join(left.split(".")[:-1])
            end = ipaddress.ip_address(f"{prefix}.{right}")
        else:
            end = ipaddress.ip_address(right)
        cur = int(start)
        while cur <= int(end):
            hosts.append(str(ipaddress.ip_address(cur)))
            cur += 1
    else:
        try:
            net = ipaddress.ip_network(spec, strict=False)
            hosts = [str(h) for h in net.hosts()] or [str(net.network_address)]
        except ValueError:
            hosts = [spec]   # single hostname / IP

    return [(h, p) for h in hosts for p in ports]


# ── main ──────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> None:
    print(BANNER, file=sys.stderr)

    parser = argparse.ArgumentParser(
        prog="python -m dicomrecon discover",
        add_help=True,
        description=(
            "Scan a network range for DICOM services.\n\n"
            "For each open port, sends C-ECHO with common AE titles until one\n"
            "is accepted.  Reports host, port, responding AET and round-trip time."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "network",
        help="Target: CIDR (192.168.1.0/24), range (192.168.1.1-254), or single IP",
    )

    scan = parser.add_argument_group("scan options")
    scan.add_argument(
        "-p", "--ports",
        default="104,11112,4242,2762",
        metavar="PORTS",
        help="comma-separated ports to probe (default: 104,11112,4242,2762)",
    )
    scan.add_argument(
        "-t", "--timeout",
        type=float, default=2.0, metavar="SECS",
        help="per-probe timeout in seconds (default: 2.0)",
    )
    scan.add_argument(
        "-w", "--workers",
        type=int, default=64, metavar="N",
        help="concurrent probe threads (default: 64)",
    )
    scan.add_argument(
        "-aec", "--calling-aet",
        default="DICOMRECON", metavar="AET",
        help="calling AE title to use in probes (default: DICOMRECON)",
    )
    scan.add_argument(
        "--aets",
        metavar="AET,...",
        help="override the list of called AETs to try (comma-separated)",
    )

    log = parser.add_argument_group("logging")
    log.add_argument("-d", "--debug", action="store_true")
    log.add_argument("--ts",          action="store_true")

    options = parser.parse_args(argv)
    logger.init(timestamps=options.ts, debug=options.debug)

    try:
        ports = [int(p.strip()) for p in options.ports.split(",")]
    except ValueError:
        logger.LOG.error("Invalid port list — use comma-separated integers, e.g. 104,11112")
        sys.exit(1)

    aets = [a.strip() for a in options.aets.split(",")] if options.aets else None

    targets = _parse_targets(options.network, ports)
    host_count = len(set(h for h, _ in targets))

    logger.LOG.info(f"Network  : {options.network}")
    logger.LOG.info(f"Ports    : {options.ports}")
    logger.LOG.info(
        f"Probes   : {host_count} host(s) × {len(ports)} port(s)"
        f" = {len(targets)} total"
    )
    logger.LOG.info(
        f"Timeout  : {options.timeout}s"
        f"  workers={options.workers}"
        f"  calling-aet={options.calling_aet}"
    )
    from dicomrecon.pentest.scanner import scan as _scan, COMMON_AETS

    if options.aets:
        logger.LOG.info(f"AETs     : {options.aets}")
    else:
        logger.LOG.info(f"AETs     : built-in list ({len(COMMON_AETS)} entries)")

    # Progress bar written to stderr so stdout stays clean for piping
    _done = [0]

    def _progress(done: int, total: int) -> None:
        pct = done * 100 // total
        bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
        print(
            f"\r[*] [{bar}] {done}/{total}",
            end="", flush=True, file=sys.stderr,
        )

    results = _scan(
        targets,
        calling_aet=options.calling_aet,
        timeout=options.timeout,
        workers=options.workers,
        aets=aets,
        progress_cb=_progress,
    )

    print("", file=sys.stderr)  # end progress line

    dicom_results  = [r for r in results if r["ms"] is not None]
    tcp_only       = [r for r in results if r["ms"] is None]

    if not results:
        logger.LOG.info("No open DICOM ports found.")
        sys.exit(0)

    # ── DICOM services (C-ECHO responded) ─────────────────────────────────
    if dicom_results:
        logger.LOG.success(  # type: ignore[attr-defined]
            f"Found {len(dicom_results)} DICOM service(s):"
        )
        rows = [
            [r["host"], r["port"], r["called_aet"], f"{r['ms']:.1f} ms"]
            for r in dicom_results
        ]
        hdrs = ["Host", "Port", "Called AET", "C-ECHO RTT"]
        if _HAS_TABULATE:
            print(tabulate(rows, headers=hdrs, tablefmt="simple"))
        else:
            fmt = f"{{:<18}} {{:<8}} {{:<20}} {{}}"
            print(fmt.format(*hdrs))
            for row in rows:
                print(fmt.format(*row))

    # ── TCP-open but no C-ECHO (strict AET gating?) ───────────────────────
    if tcp_only:
        print("", file=sys.stderr)
        logger.LOG.warning(
            f"{len(tcp_only)} port(s) are open but did not respond to C-ECHO "
            f"(strict AET whitelist?):"
        )
        for r in tcp_only:
            logger.LOG.warning(f"  {r['host']}:{r['port']}")

    sys.exit(0 if dicom_results else 1)
