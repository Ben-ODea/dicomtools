"""
python -m dicomtools <command> [options]
"""
import importlib
import sys

from dicomtools.version import BANNER

# ── command registry ──────────────────────────────────────────────────────────
# Each entry: command_name -> (module_path, one-line description)

_STANDARD: dict[str, tuple[str, str]] = {
    "ping":  ("dicomtools.commands.ping",  "C-ECHO    — verify connectivity with an AE"),
    "store": ("dicomtools.commands.store", "C-STORE   — send DICOM files to a Storage SCP"),
    "find":  ("dicomtools.commands.find",  "C-FIND    — query a PACS or modality worklist"),
    "move":  ("dicomtools.commands.move",  "C-MOVE    — request a PACS to push instances"),
    "get":   ("dicomtools.commands.get",   "C-GET     — retrieve instances directly from a PACS"),
    "scp":   ("dicomtools.commands.scp",   "SCP       — run a multi-service DICOM server"),
}

_PENTEST: dict[str, tuple[str, str]] = {
    "discover":    ("dicomtools.commands.discover",
                    "DISCOVER    — scan network for DICOM services via C-ECHO probing"),
    "aetbrute":    ("dicomtools.commands.aetbrute",
                    "AETBRUTE    — brute-force called/calling AE title acceptance"),
    "dump":        ("dicomtools.commands.dump",
                    "DUMP        — hierarchical C-FIND tree walk (Patient→Study→Series→Image)"),
    "exfil":       ("dicomtools.commands.exfil",
                    "EXFIL       — bulk C-FIND enumerate + C-GET retrieve all studies"),
    "fuzz":        ("dicomtools.commands.fuzz",
                    "FUZZ        — C-STORE fuzzer; send malformed datasets, log responses"),
    "simulate":    ("dicomtools.commands.simulate",
                    "SIMULATE    — rogue SCP pre-loaded with synthetic patient data"),
    "storereject": ("dicomtools.commands.storereject",
                    "STOREREJECT — C-STORE rejection SCP; configurable failure status codes"),
    "wlpoison":    ("dicomtools.commands.wlpoison",
                    "WLPOISON    — modality worklist SCP serving poisoned worklist items"),
}

_ALL: dict[str, tuple[str, str]] = {**_STANDARD, **_PENTEST}


# ── help ──────────────────────────────────────────────────────────────────────

def _usage() -> None:
    print(BANNER, file=sys.stderr)
    print("usage: python -m dicomtools <command> [options]\n", file=sys.stderr)

    print("commands:", file=sys.stderr)
    for name, (_, desc) in _STANDARD.items():
        print(f"  {name:<14} {desc}", file=sys.stderr)

    print(file=sys.stderr)
    print("pentesting:", file=sys.stderr)
    for name, (_, desc) in _PENTEST.items():
        print(f"  {name:<14} {desc}", file=sys.stderr)

    print(
        "\nRun 'python -m dicomtools <command> --help' for per-command options.\n",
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
