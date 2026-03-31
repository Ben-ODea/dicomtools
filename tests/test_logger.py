"""Tests for dicomrecon.logger."""
import logging
import dicomrecon.logger as logger_mod
from dicomrecon.logger import init, LOG, SUCCESS


# ── custom level ──────────────────────────────────────────────────────────────

def test_success_level_value():
    assert SUCCESS == 25


def test_success_level_between_info_and_warning():
    assert logging.INFO < SUCCESS < logging.WARNING


def test_success_level_registered():
    assert logging.getLevelName(SUCCESS) == "SUCCESS"


def test_logger_has_success_method():
    assert hasattr(LOG, "success")
    assert callable(LOG.success)


# ── LOG object ────────────────────────────────────────────────────────────────

def test_log_is_logger():
    assert isinstance(LOG, logging.Logger)


def test_log_name():
    assert LOG.name == "dicomrecon"


# ── init ──────────────────────────────────────────────────────────────────────

def test_init_runs_without_error():
    init()


def test_init_debug_mode():
    init(debug=True)
    root = logging.getLogger()
    assert root.level == logging.DEBUG


def test_init_info_mode():
    init(debug=False)
    root = logging.getLogger()
    assert root.level == logging.INFO


def test_init_suppresses_noisy_loggers():
    init(debug=False)
    assert logging.getLogger("pynetdicom").level == logging.WARNING
    assert logging.getLogger("pydicom").level == logging.WARNING


def test_init_debug_does_not_suppress_noisy_loggers():
    init(debug=True)
    # pynetdicom/pydicom loggers should not be clamped in debug mode
    assert logging.getLogger("pynetdicom").level != logging.WARNING


def test_init_timestamps_flag():
    # Should not raise whether timestamps=True or False
    init(timestamps=True)
    init(timestamps=False)


def test_init_clears_previous_handlers():
    init()
    init()  # second call should not add duplicate handlers
    root = logging.getLogger()
    assert len(root.handlers) == 1
