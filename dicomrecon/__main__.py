"""
python -m dicomrecon <command> [options]
"""
import importlib
import sys

from dicomrecon.version import BANNER

# ── command registry ──────────────────────────────────────────────────────────
# Each entry: command_name -> (module_path, one-line description)

_STANDARD: dict[str, tuple[str, str]] = {
    "ping":  ("dicomrecon.commands.ping",  "C-ECHO    — verify connectivity with an AE"),
    "store": ("dicomrecon.commands.store", "C-STORE   — send DICOM files to a Storage SCP"),
    "find":  ("dicomrecon.commands.find",  "C-FIND    — query a PACS or modality worklist"),
    "move":  ("dicomrecon.commands.move",  "C-MOVE    — request a PACS to push instances"),
    "get":   ("dicomrecon.commands.get",   "C-GET     — retrieve instances directly from a PACS"),
    "scp":   ("dicomrecon.commands.scp",   "SCP       — run a multi-service DICOM server"),
}

_PENTEST: dict[str, tuple[str, str]] = {
    "discover":    ("dicomrecon.commands.discover",
                    "DISCOVER    — scan network for DICOM services via C-ECHO probing"),
    "aetbrute":    ("dicomrecon.commands.aetbrute",
                    "AETBRUTE    — brute-force called/calling AE title acceptance"),
    "dump":        ("dicomrecon.commands.dump",
                    "DUMP        — hierarchical C-FIND tree walk (Patient→Study→Series→Image)"),
    "exfil":       ("dicomrecon.commands.exfil",
                    "EXFIL       — bulk C-FIND enumerate + C-GET retrieve all studies"),
    "fuzz":        ("dicomrecon.commands.fuzz",
                    "FUZZ        — C-STORE fuzzer; send malformed datasets, log responses"),
    "simulate":    ("dicomrecon.commands.simulate",
                    "SIMULATE    — rogue SCP pre-loaded with synthetic patient data"),
    "storereject": ("dicomrecon.commands.storereject",
                    "STOREREJECT — C-STORE rejection SCP; configurable failure status codes"),
    "wlpoison":    ("dicomrecon.commands.wlpoison",
                    "WLPOISON    — modality worklist SCP serving poisoned worklist items"),
}

_ALL: dict[str, tuple[str, str]] = {**_STANDARD, **_PENTEST}


# ── help ──────────────────────────────────────────────────────────────────────

def _usage() -> None:
    print(BANNER, file=sys.stderr)
    print("usage: python -m dicomrecon <command> [options]\n", file=sys.stderr)

    print("commands:", file=sys.stderr)
    for name, (_, desc) in _STANDARD.items():
        print(f"  {name:<14} {desc}", file=sys.stderr)

    print(file=sys.stderr)
    print("pentesting:", file=sys.stderr)
    for name, (_, desc) in _PENTEST.items():
        print(f"  {name:<14} {desc}", file=sys.stderr)

    print(
        "\nRun 'python -m dicomrecon <command> --help' for per-command options.\n",
        file=sys.stderr,
    )


# ── dispatcher ────────────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        _usage()
        sys.exit(0)

    cmd = sys.argv[1]
    if cmd not in _ALL:
        print(f"[-] Unknown command '{cmd}'", file=sys.stderr)
        print(f"    Available: {', '.join(_ALL)}", file=sys.stderr)
        sys.exit(1)

    module_path, _ = _ALL[cmd]
    sys.argv = [f"dicom{cmd}"] + sys.argv[2:]
    mod = importlib.import_module(module_path)
    mod.main()  # type: ignore[attr-defined]


if __name__ == "__main__":
    main()
