"""
dicomrecon — DICOM testing toolkit (SCU + SCP + pentest).

AI context
----------
Full API reference, CLI usage, and conventions are in CLAUDE.md at the
project root.  If you are an AI assistant helping with this package,
read AGENTS.md first — it covers every command, library API, and the
rules that must not be broken (Python 3.12 only, Impacket CLI pattern,
DicomSCP flag names, etc.).
"""
from dicomrecon.version import VERSION, BANNER

__version__ = VERSION
__all__ = ["VERSION", "BANNER"]
