"""
Parse DICOM target strings.

Supported formats
-----------------
  host
  host:port
  CALLED_AET@host
  CALLED_AET@host:port

The calling AE title is always supplied separately (--calling-aet / -aec).
"""
import re
from dataclasses import dataclass, field

DEFAULT_PORT         = 104
DEFAULT_CALLED_AET   = "ANY-SCP"
DEFAULT_CALLING_AET  = "DICOMTOOLS"

_TARGET_RE = re.compile(
    r"^(?:(?P<called_aet>[A-Za-z0-9_\-\.]{1,16})@)?"  # optional CALLED_AET@
    r"(?P<host>[A-Za-z0-9_\-\.]+)"                      # hostname / IP
    r"(?::(?P<port>\d{1,5}))?$"                         # optional :port
)


@dataclass
class DicomTarget:
    host:        str
    port:        int   = DEFAULT_PORT
    called_aet:  str   = DEFAULT_CALLED_AET
    calling_aet: str   = DEFAULT_CALLING_AET

    def __str__(self) -> str:
        return f"{self.called_aet}@{self.host}:{self.port} (from {self.calling_aet})"


def parse_target(target_str: str, calling_aet: str = DEFAULT_CALLING_AET) -> DicomTarget:
    """
    Parse a target string into a DicomTarget.

    Raises ValueError on bad input.
    """
    m = _TARGET_RE.match(target_str.strip())
    if not m:
        raise ValueError(
            f"Cannot parse target '{target_str}'.  "
            f"Expected: [CALLED_AET@]host[:port]"
        )

    host       = m.group("host")
    port       = int(m.group("port")) if m.group("port") else DEFAULT_PORT
    called_aet = (m.group("called_aet") or DEFAULT_CALLED_AET).upper()

    if not (1 <= port <= 65535):
        raise ValueError(
            f"Port {port} is out of range.  Must be 1–65535."
        )

    return DicomTarget(
        host=host,
        port=port,
        called_aet=called_aet,
        calling_aet=calling_aet.upper(),
    )
