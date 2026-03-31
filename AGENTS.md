# dicomtools — Agent Context

DICOM testing toolkit for security and compliance testing of medical imaging systems.
Built for Python 3.12 with pynetdicom ≥ 2.1.0.

**Context:** This is a pentest/compliance tool for validating DICOM implementations.
All tools are intended for use against systems you own or have written authorisation
to test.

---

## Running tools

```bash
venv/bin/python -m dicomtools <command> [options]
venv/bin/python -m dicomtools --help        # list all commands
venv/bin/python -m dicomtools <cmd> --help  # per-command help
```

**Never use system Python.** The venv is at `venv/` and must be Python 3.12.

---

## Target syntax

All SCU commands accept a positional `target` argument:

```
[CALLED_AET@]host[:port]

Examples:
  192.168.1.10              → AET=ANY-SCP  port=104
  192.168.1.10:11112        → AET=ANY-SCP  port=11112
  PACS01@192.168.1.10       → AET=PACS01   port=104
  PACS01@192.168.1.10:11112 → AET=PACS01   port=11112
```

Parsed by `dicomtools.target.parse_target(s, calling_aet=...)` → `DicomTarget`.

```python
from dicomtools.target import parse_target
t = parse_target("PACS@10.0.0.1:11112", calling_aet="MYAE")
# t.host, t.port, t.called_aet, t.calling_aet
```

---

## Standard SCU commands

| Command | DICOM service | Purpose |
|---------|--------------|---------|
| `ping`  | C-ECHO       | Verify connectivity; `-n N` repeats |
| `store` | C-STORE      | Send DICOM files/dirs to a Storage SCP |
| `find`  | C-FIND       | Query PACS (`-l patient/study/series/image`, `-q KEY=VAL`) |
| `move`  | C-MOVE       | Ask PACS to push instances to a dest AET |
| `get`   | C-GET        | Pull instances directly; `-o DIR` output dir |
| `scp`   | multi-service| Run a full DICOM server (store + find + move + get + worklist) |

---

## Pentest / compliance commands

| Command       | Purpose |
|---------------|---------|
| `discover`    | Scan network for DICOM services (C-ECHO probe, CIDR/range input) |
| `aetbrute`    | Brute-force called or calling AE title acceptance |
| `dump`        | Hierarchical C-FIND tree walk: Patient → Study → Series → Image |
| `exfil`       | Enumerate all studies (C-FIND) then retrieve them (C-GET) |
| `fuzz`        | Send malformed C-STORE datasets; detect crashes (DROP) vs rejections |
| `simulate`    | Rogue SCP with synthetic patient data (tests unauthorised access) |
| `storereject` | SCP that returns configurable failure codes for every C-STORE |
| `wlpoison`    | Worklist SCP that serves SQL-injection / oversized / format-string payloads |

### Key pentest flags

```bash
# discover — network scan
python -m dicomtools discover 192.168.1.0/24 -p 104,11112 -w 64

# aetbrute — called AET enumeration
python -m dicomtools aetbrute PACS@10.0.0.1 -m called
# aetbrute — calling AET whitelist bypass
python -m dicomtools aetbrute PACS@10.0.0.1 -m calling

# dump — enumerate all metadata
python -m dicomtools dump PACS@10.0.0.1 --depth instance --format json -o out.json

# exfil — enumerate + download everything
python -m dicomtools exfil PACS@10.0.0.1 --dry-run          # enumerate only
python -m dicomtools exfil PACS@10.0.0.1 -o ./exfil_out     # retrieve files

# fuzz — malformed dataset fuzzing
python -m dicomtools fuzz PACS@10.0.0.1 --list              # show case labels
python -m dicomtools fuzz PACS@10.0.0.1 --cases 'sqli_*'    # run SQL-injection subset

# storereject — SCP that rejects every C-STORE
python -m dicomtools storereject --status 0xA700 --accept-first 3 --abort-after 10

# wlpoison — worklist with injection payloads
python -m dicomtools wlpoison --category sqli --ratio 0.5 --fields PatientName,AccessionNumber
```

---

## Python library API

### `dicomtools.target`

```python
from dicomtools.target import parse_target, DicomTarget
target = parse_target("PACS@host:11112", calling_aet="DICOMTOOLS")
```

### `dicomtools.scu.*`

```python
from dicomtools.scu.echo  import c_echo    # (target) -> bool
from dicomtools.scu.store import c_store   # (target, paths) -> (ok, fail)
from dicomtools.scu.find  import c_find    # (target, level, filters) -> [Dataset]
from dicomtools.scu.move  import c_move    # (target, dest_aet, level, filters) -> (done,fail,warn)
from dicomtools.scu.get   import c_get     # (target, level, filters, output_dir) -> (ok, fail)
```

`c_find` levels: `"patient"` | `"study"` | `"series"` | `"image"` | `"worklist"`

### `dicomtools.scp.server.DicomSCP`

```python
from dicomtools.scp.server import DicomSCP

server = DicomSCP(ae_title="TESTSCP", host="0.0.0.0", port=11112)
server.enable_store    = True   # default True
server.enable_find     = True
server.enable_move     = True
server.enable_get      = True
server.enable_worklist = False
server.save_files      = True   # write received instances to disk
server.storage_dir     = "./received"
server.worklist        = [ds1, ds2, ...]   # list[pydicom.Dataset]
server.start(block=True)
server.stop()
```

Subclass `DicomSCP` and override `_handle_store(event) -> int` to customise store behaviour
(see `storereject.py`).

### `dicomtools.pentest.scanner`

```python
from dicomtools.pentest.scanner import probe, scan

result = probe("192.168.1.10", 11112)
# {"host": ..., "port": ..., "called_aet": ..., "ms": ...} or None

results = scan(
    targets=[(host, port), ...],
    calling_aet="DICOMTOOLS",
    timeout=2.0,
    workers=64,
    aets=None,          # None = use built-in COMMON_AETS list
    progress_cb=None,
)
```

### `dicomtools.pentest.wordlists`

```python
from dicomtools.pentest.wordlists import (
    VENDOR_AETS,   # ~60 common DICOM AE titles for aetbrute/discover
    FUZZ_SQLI,     # SQL injection strings
    FUZZ_LONG,     # oversized strings (buffer overflow)
    FUZZ_FORMAT,   # printf-style format strings
    FUZZ_NULL,     # null bytes / control characters
)
```

### `dicomtools.pentest.fuzzer`

```python
from dicomtools.pentest.fuzzer import generate_fuzz_cases
cases = generate_fuzz_cases()   # list[pydicom.Dataset] — each has ._fuzz_label
```

---

## Logger

```python
import dicomtools.logger as logger
logger.init(timestamps=False, debug=False)   # call once at startup
logger.LOG.info("message")
logger.LOG.warning("message")
logger.LOG.error("message")
logger.LOG.success("message")   # green; non-standard level added by this package
```

---

## Conventions (do not break)

- **Python 3.12 only** — pynetdicom / pydicom incompatible with 3.13.
- **CLI pattern:** banner → argparse with named groups → `parse_target` → operation → `sys.exit`.
  Mirror the style of existing commands (`ping.py`, `store.py`, etc.).
- **SCP flag names:** `enable_store`, `enable_find`, `enable_move`, `enable_get`,
  `enable_worklist`, `save_files` — always use these names.
- **No direct pynetdicom imports in commands** — go through `dicomtools.scu.*` or
  `dicomtools.scp.server`.
- **Thread safety:** `DicomSCP` handlers run in pynetdicom threads.  Protect shared
  state with `threading.Lock` (see `StoreRejectSCP._lock`).
