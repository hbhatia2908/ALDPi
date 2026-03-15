"""
GPIO-based heater and cooler zone control for the pilot reactor.

Design
------
Each HeaterZone / CoolerZone wraps a single relay output wired to a
gpiozero LED (open-collector / active-high relay logic).

ThermalZone pairs one HeaterZone with one optional CoolerZone and
implements simple bang-bang (on/off) control with a deadband:

  - If temperature < (setpoint - deadband/2)  → heater ON,  cooler OFF
  - If temperature > (setpoint + deadband/2)  → heater OFF, cooler ON
  - Otherwise                                 → hold current state

All GPIO is managed via gpiozero so pin cleanup is handled automatically
when objects are garbage-collected or when cleanup() is called explicitly.
"""

import logging
from typing import Optional

from gpiozero import LED, Device
from gpiozero.pins.mock import MockFactory   # used when GPIO is unavailable

from .config import HeaterZoneConfig, CoolerZoneConfig

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional mock mode (for development/testing on a non-Pi machine)
# ---------------------------------------------------------------------------

_MOCK_GPIO = False

def enable_mock_gpio():
    """
    Call this before creating any zone objects to use a software mock
    instead of real GPIO pins (useful for unit tests or development on x86).
    """
    global _MOCK_GPIO
    Device.pin_factory = MockFactory()
    _MOCK_GPIO = True
    log.warning("GPIO mock mode enabled – no physical pins will be driven")


# ---------------------------------------------------------------------------
# HeaterZone
# ---------------------------------------------------------------------------

class HeaterZone:
    """Controls a single relay that drives a heater element."""

    def __init__(self, cfg: HeaterZoneConfig):
        self.cfg = cfg
        self._relay = LED(cfg.gpio_pin)
        self._relay.off()          # ensure heater is off at startup
        log.info("HeaterZone '%s' initialised on GPIO %d", cfg.name, cfg.gpio_pin)

    # ------------------------------------------------------------------ public

    @property
    def name(self) -> str:
        return self.cfg.name

    @property
    def is_on(self) -> bool:
        return bool(self._relay.is_lit)

    def on(self):
        if not self._relay.is_lit:
            self._relay.on()
            log.debug("Heater '%s' ON", self.cfg.name)

    def off(self):
        if self._relay.is_lit:
            self._relay.off()
            log.debug("Heater '%s' OFF", self.cfg.name)

    def cleanup(self):
        self._relay.off()
        self._relay.close()


# ---------------------------------------------------------------------------
# CoolerZone
# ---------------------------------------------------------------------------

class CoolerZone:
    """Controls a single relay that drives a cooler element (fan, chiller, etc.)."""

    def __init__(self, cfg: CoolerZoneConfig):
        self.cfg = cfg
        self._relay = LED(cfg.gpio_pin)
        self._relay.off()
        log.info("CoolerZone '%s' initialised on GPIO %d", cfg.name, cfg.gpio_pin)

    @property
    def name(self) -> str:
        return self.cfg.name

    @property
    def is_on(self) -> bool:
        return bool(self._relay.is_lit)

    def on(self):
        if not self._relay.is_lit:
            self._relay.on()
            log.debug("Cooler '%s' ON", self.cfg.name)

    def off(self):
        if self._relay.is_lit:
            self._relay.off()
            log.debug("Cooler '%s' OFF", self.cfg.name)

    def cleanup(self):
        self._relay.off()
        self._relay.close()


# ---------------------------------------------------------------------------
# ThermalZone  (bang-bang control)
# ---------------------------------------------------------------------------

class ThermalZone:
    """
    Pairs a heater (required) with an optional cooler and implements
    simple bang-bang temperature control.

    Parameters
    ----------
    heater       : HeaterZone
    cooler       : CoolerZone or None
    setpoint_c   : target temperature in °C  (can be changed at runtime)
    deadband_c   : ±half-deadband around the setpoint  (default 2 °C)
    """

    def __init__(
        self,
        heater: HeaterZone,
        cooler: Optional[CoolerZone] = None,
        setpoint_c: float = 25.0,
        deadband_c: float = 2.0,
    ):
        self.heater = heater
        self.cooler = cooler
        self.setpoint_c = setpoint_c
        self.deadband_c = deadband_c
        self._enabled = False
        self._last_temperature: float = float('nan')

    # ------------------------------------------------------------------ public

    @property
    def name(self) -> str:
        return self.heater.name

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def last_temperature(self) -> float:
        return self._last_temperature

    def enable(self):
        self._enabled = True
        log.info("ThermalZone '%s' enabled (setpoint=%.1f°C)", self.name, self.setpoint_c)

    def disable(self):
        """Disable control and turn off both heater and cooler."""
        self._enabled = False
        self.heater.off()
        if self.cooler:
            self.cooler.off()
        log.info("ThermalZone '%s' disabled", self.name)

    def emergency_off(self):
        """Immediately cut heater and cooler regardless of control state."""
        self.heater.off()
        if self.cooler:
            self.cooler.off()
        log.warning("ThermalZone '%s' emergency OFF", self.name)

    def update(self, temperature_c: float):
        """
        Called periodically with the latest measured temperature.
        Adjusts heater / cooler outputs based on bang-bang logic.

        Does nothing if the zone is not enabled or the temperature is nan.
        """
        self._last_temperature = temperature_c

        if not self._enabled:
            return

        import math
        if math.isnan(temperature_c):
            log.warning("ThermalZone '%s': nan temperature – holding outputs", self.name)
            return

        low_threshold = self.setpoint_c - self.deadband_c / 2.0
        high_threshold = self.setpoint_c + self.deadband_c / 2.0

        if temperature_c < low_threshold:
            # Too cold → heat
            self.heater.on()
            if self.cooler:
                self.cooler.off()

        elif temperature_c > high_threshold:
            # Too hot → cool
            self.heater.off()
            if self.cooler:
                self.cooler.on()
        # Within deadband: do nothing (hysteresis)

    def status(self) -> dict:
        return {
            'zone': self.name,
            'enabled': self._enabled,
            'setpoint_c': self.setpoint_c,
            'temperature_c': self._last_temperature,
            'heater_on': self.heater.is_on,
            'cooler_on': self.cooler.is_on if self.cooler else None,
        }

    def cleanup(self):
        self.disable()
        self.heater.cleanup()
        if self.cooler:
            self.cooler.cleanup()
