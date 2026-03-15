"""
Safety interlock and watchdog for the pilot reactor.

Architecture
------------
SafetyMonitor runs in its own daemon thread and periodically evaluates
a set of Condition callables.  If any condition fails a configurable
number of consecutive times, it fires a list of ShutdownAction callables
(typically "turn everything off") and sets an internal fault flag.

The reactor controller registers conditions and actions; the monitor
thread handles the timing and escalation.

Usage
-----
    monitor = SafetyMonitor(cfg.safety)
    monitor.add_condition("pressure_ok",
        lambda: pressure_sensor.last_value < cfg.safety.max_pressure_torr,
        retries=cfg.safety.pressure_fault_retries)
    monitor.add_shutdown_action(controller.emergency_shutdown)
    monitor.start()
    ...
    monitor.stop()
"""

import logging
import math
import threading
import time
from typing import Callable, Dict, List, Optional

from .config import SafetyConfig

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

class _ConditionEntry:
    def __init__(self, name: str, fn: Callable[[], bool], max_retries: int):
        self.name = name
        self.fn = fn
        self.max_retries = max_retries
        self.fail_count = 0


# ---------------------------------------------------------------------------
# SafetyMonitor
# ---------------------------------------------------------------------------

class SafetyMonitor:
    """
    Continuously evaluates safety conditions and triggers shutdown actions
    when any condition fails max_retries consecutive times.
    """

    def __init__(self, cfg: SafetyConfig):
        self.cfg = cfg
        self._conditions: List[_ConditionEntry] = []
        self._shutdown_actions: List[Callable[[], None]] = []
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._fault = threading.Event()
        self._fault_reason: str = ''
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ public

    @property
    def fault_active(self) -> bool:
        """True if a safety fault has been declared."""
        return self._fault.is_set()

    @property
    def fault_reason(self) -> str:
        return self._fault_reason

    def add_condition(
        self,
        name: str,
        fn: Callable[[], bool],
        retries: Optional[int] = None,
    ):
        """
        Register a condition.

        Parameters
        ----------
        name    : human-readable label for log messages
        fn      : callable returning True (safe) or False (unsafe)
        retries : how many consecutive failures before escalating
                  (defaults to cfg.pressure_fault_retries)
        """
        max_retries = retries if retries is not None else self.cfg.pressure_fault_retries
        with self._lock:
            self._conditions.append(_ConditionEntry(name, fn, max_retries))
        log.debug("SafetyMonitor: condition '%s' registered", name)

    def add_shutdown_action(self, fn: Callable[[], None]):
        """Register a callable to be invoked on safety fault."""
        with self._lock:
            self._shutdown_actions.append(fn)

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name='SafetyMonitor',
            daemon=True,
        )
        self._thread.start()
        log.info("SafetyMonitor started (interval=%.1fs)", self.cfg.watchdog_interval_s)

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=self.cfg.watchdog_interval_s * 2)
        log.info("SafetyMonitor stopped")

    def reset_fault(self):
        """Clear a latched fault (call only after the underlying issue is resolved)."""
        with self._lock:
            for c in self._conditions:
                c.fail_count = 0
        self._fault.clear()
        self._fault_reason = ''
        log.warning("SafetyMonitor: fault cleared by operator")

    # ----------------------------------------------------------------- private

    def _loop(self):
        while not self._stop_event.is_set():
            if not self._fault.is_set():
                self._evaluate()
            time.sleep(self.cfg.watchdog_interval_s)

    def _evaluate(self):
        with self._lock:
            conditions = list(self._conditions)

        for entry in conditions:
            try:
                ok = bool(entry.fn())
            except Exception as exc:
                log.error("SafetyMonitor: exception in condition '%s': %s", entry.name, exc)
                ok = False

            if ok:
                entry.fail_count = 0
            else:
                entry.fail_count += 1
                log.warning(
                    "SafetyMonitor: condition '%s' FAILED (%d/%d)",
                    entry.name, entry.fail_count, entry.max_retries,
                )
                if entry.fail_count >= entry.max_retries:
                    self._trigger_fault(entry.name)
                    return

    def _trigger_fault(self, reason: str):
        self._fault_reason = reason
        self._fault.set()
        log.critical("SAFETY FAULT: condition '%s' – executing shutdown actions", reason)
        with self._lock:
            actions = list(self._shutdown_actions)
        for action in actions:
            try:
                action()
            except Exception as exc:
                log.error("SafetyMonitor: shutdown action raised %s", exc)


# ---------------------------------------------------------------------------
# Built-in condition factories (convenience)
# ---------------------------------------------------------------------------

def pressure_below(sensor, max_torr: float) -> Callable[[], bool]:
    """Returns a condition callable: True if sensor.last_value < max_torr."""
    def _check():
        val = sensor.last_value
        if math.isnan(val):
            return True   # Treat NaN as non-tripping (sensor may be disconnected)
        return val < max_torr
    return _check


def temperature_in_range(
    zone,
    min_c: float,
    max_c: float,
) -> Callable[[], bool]:
    """Returns a condition callable: True if zone.last_temperature is within bounds."""
    def _check():
        val = zone.last_temperature
        if math.isnan(val):
            return True   # NaN = sensor fault, handled separately
        return min_c <= val <= max_c
    return _check
