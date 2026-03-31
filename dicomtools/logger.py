"""
Impacket-style coloured logger for dicomtools.

Levels & prefixes
-----------------
  DEBUG    [*]  dark-grey
  INFO     [*]  cyan
  SUCCESS  [+]  green      (custom level 25, between INFO and WARNING)
  WARNING  [!]  yellow
  ERROR    [-]  red
  CRITICAL [-]  bold-red
"""
import logging
import sys
from datetime import datetime

# ── custom SUCCESS level ──────────────────────────────────────────────────────
SUCCESS = 25
logging.addLevelName(SUCCESS, "SUCCESS")

def _success(self: logging.Logger, message: object, *args, **kwargs) -> None:
    if self.isEnabledFor(SUCCESS):
        self._log(SUCCESS, message, args, **kwargs)  # type: ignore[attr-defined]

logging.Logger.success = _success  # type: ignore[attr-defined]

# ── colour support ────────────────────────────────────────────────────────────
try:
    import colorama
    colorama.init(autoreset=True)
    _HAS_COLOR = True
except ImportError:
    _HAS_COLOR = False

_C_RESET    = "\033[0m"
_C_DGREY    = "\033[90m"
_C_CYAN     = "\033[36m"
_C_GREEN    = "\033[32m"
_C_YELLOW   = "\033[33m"
_C_RED      = "\033[31m"
_C_BOLD_RED = "\033[1;31m"


class _ImpacketFormatter(logging.Formatter):
    """Formats records exactly like Impacket's logger."""

    _ATTRS: dict[int, tuple[str, str]] = {
        logging.DEBUG:    (_C_DGREY,    "[*]"),
        logging.INFO:     (_C_CYAN,     "[*]"),
        SUCCESS:          (_C_GREEN,    "[+]"),
        logging.WARNING:  (_C_YELLOW,   "[!]"),
        logging.ERROR:    (_C_RED,      "[-]"),
        logging.CRITICAL: (_C_BOLD_RED, "[-]"),
    }

    def __init__(self, timestamps: bool = False) -> None:
        super().__init__()
        self.timestamps = timestamps

    def format(self, record: logging.LogRecord) -> str:
        color, prefix = self._ATTRS.get(record.levelno, (_C_CYAN, "[*]"))
        msg = record.getMessage()

        if self.timestamps:
            ts   = datetime.now().strftime("%H:%M:%S")
            body = f"{prefix} {ts} {msg}"
        else:
            body = f"{prefix} {msg}"

        line = f"{color}{body}{_C_RESET}" if _HAS_COLOR else body

        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


# ── public API ────────────────────────────────────────────────────────────────

def init(timestamps: bool = False, debug: bool = False) -> None:
    """
    Configure the root logger.  Call once at program start.

    Suppresses pynetdicom / pydicom chatter unless *debug* is True.
    """
    root = logging.getLogger()
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        _ImpacketFormatter(timestamps=timestamps) if _HAS_COLOR
        else logging.Formatter(
            ("%(asctime)s " if timestamps else "") + "[%(levelname)s] %(message)s"
        )
    )
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if debug else logging.INFO)

    # Silence noisy third-party loggers unless debug is on
    for noisy in ("pynetdicom", "pydicom"):
        level = logging.WARNING if not debug else logging.NOTSET
        logging.getLogger(noisy).setLevel(level)


# Module-level logger for convenience
LOG: logging.Logger = logging.getLogger("dicomtools")
