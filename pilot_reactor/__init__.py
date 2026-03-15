"""
Pilot Reactor Control Package
==============================
Modular control system for a pilot reactor, managing:
  - Serial device communication (pressure sensors, flow controllers, thermocouple readers)
  - GPIO-based heater and cooler zone control
  - Safety interlocks and watchdog monitoring
  - Data logging

Usage:
    from pilot_reactor import ReactorController
    reactor = ReactorController()
    reactor.start()
"""

from .reactor_controller import ReactorController
from .config import ReactorConfig

__all__ = ["ReactorController", "ReactorConfig"]
