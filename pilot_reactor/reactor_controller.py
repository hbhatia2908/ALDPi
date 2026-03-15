"""
Pilot Reactor Controller
========================
Orchestrates all subsystems:
  - Serial devices (pressure, flow, thermocouple)
  - Thermal zones (heater + cooler GPIO control)
  - Safety monitor (interlock watchdog)
  - Data logger (CSV + ring buffer)

Lifecycle
---------
    controller = ReactorController()          # uses default ReactorConfig
    controller.start()                        # starts background threads
    controller.set_zone_setpoint(0, 200.0)    # set Zone1 to 200 °C
    controller.enable_zone(0)                 # enable bang-bang control
    ...
    controller.stop()                         # graceful shutdown

All public methods are thread-safe and can be called from a GUI thread.
"""

import logging
import math
import threading
import time
from typing import Dict, List, Optional

import RPi.GPIO as GPIO

from .config import ReactorConfig
from .data_logger import DataLogger
from .io_control import CoolerZone, HeaterZone, ThermalZone
from .safety import SafetyMonitor, pressure_below, temperature_in_range
from .serial_devices import MassFlowController, PressureSensor, ThermocoupleReader

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# ReactorController
# ---------------------------------------------------------------------------

class ReactorController:
    """
    Top-level controller for the pilot reactor.

    Parameters
    ----------
    config : ReactorConfig (optional)
        Hardware configuration.  If omitted, the default ReactorConfig is used.
    mock_gpio : bool
        If True, use software-simulated GPIO (for testing without hardware).
    """

    def __init__(
        self,
        config: Optional[ReactorConfig] = None,
        mock_gpio: bool = False,
    ):
        self.cfg = config or ReactorConfig()

        if mock_gpio:
            from .io_control import enable_mock_gpio
            enable_mock_gpio()

        # ---- GPIO global setup ----
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        GPIO.setup(self.cfg.general_ground_pin, GPIO.OUT)
        GPIO.output(self.cfg.general_ground_pin, GPIO.LOW)

        # ---- Serial devices ----
        self.pressure_sensor = PressureSensor(self.cfg.pressure_sensor)
        self.flow_controller: Optional[MassFlowController] = (
            MassFlowController(self.cfg.flow_controller)
            if self.cfg.flow_controller else None
        )
        self.thermocouple: Optional[ThermocoupleReader] = (
            ThermocoupleReader(
                self.cfg.thermocouple_reader,
                num_channels=len(self.cfg.heater_zones),
            )
            if self.cfg.thermocouple_reader else None
        )

        # ---- Thermal zones ----
        heater_zones = [HeaterZone(c) for c in self.cfg.heater_zones]
        cooler_zones = [CoolerZone(c) for c in self.cfg.cooler_zones]

        # Pair heaters with coolers by index; extra heaters get no cooler
        self.thermal_zones: List[ThermalZone] = []
        for i, heater in enumerate(heater_zones):
            cooler = cooler_zones[i] if i < len(cooler_zones) else None
            self.thermal_zones.append(ThermalZone(heater, cooler))

        # ---- Data logger ----
        tc_columns = [f"temp_zone{i}_c" for i in range(len(self.thermal_zones))]
        flow_columns = ['flow_sccm', 'flow_setpoint_sccm'] if self.flow_controller else []
        self._logger = DataLogger(
            log_dir=self.cfg.log_dir,
            columns=['pressure_torr'] + tc_columns + flow_columns,
            flush_interval_s=self.cfg.log_interval_s,
        )

        # ---- Safety monitor ----
        self._safety = SafetyMonitor(self.cfg.safety)
        self._register_safety_conditions()

        # ---- Background threads ----
        self._stop_event = threading.Event()
        self._sensor_thread: Optional[threading.Thread] = None
        self._control_thread: Optional[threading.Thread] = None
        self._running = False

    # ================================================================ lifecycle

    def start(self):
        """Start all background threads and subsystems."""
        if self._running:
            log.warning("ReactorController.start() called while already running")
            return

        self._stop_event.clear()
        self._logger.start()
        self._safety.start()

        self._sensor_thread = threading.Thread(
            target=self._sensor_loop,
            name='SensorLoop',
            daemon=True,
        )
        self._control_thread = threading.Thread(
            target=self._control_loop,
            name='ControlLoop',
            daemon=True,
        )
        self._sensor_thread.start()
        self._control_thread.start()
        self._running = True
        log.info("ReactorController started")

    def stop(self):
        """Gracefully stop all subsystems and safe all outputs."""
        log.info("ReactorController stopping…")
        self._stop_event.set()
        self._running = False

        for zone in self.thermal_zones:
            zone.disable()

        self._safety.stop()
        self._logger.stop()

        if self._sensor_thread:
            self._sensor_thread.join(timeout=5)
        if self._control_thread:
            self._control_thread.join(timeout=5)

        GPIO.cleanup()
        log.info("ReactorController stopped")

    def emergency_shutdown(self):
        """
        Immediately cut all heaters and coolers.
        Called by the safety monitor on a fault; may also be called manually.
        """
        log.critical("EMERGENCY SHUTDOWN triggered")
        for zone in self.thermal_zones:
            zone.emergency_off()

    # ============================================================== zone control

    def set_zone_setpoint(self, zone_index: int, setpoint_c: float):
        """Set the temperature setpoint for a thermal zone."""
        zone = self._get_zone(zone_index)
        zone.setpoint_c = setpoint_c
        log.info("Zone %d setpoint → %.1f °C", zone_index, setpoint_c)

    def set_zone_deadband(self, zone_index: int, deadband_c: float):
        zone = self._get_zone(zone_index)
        zone.deadband_c = deadband_c

    def enable_zone(self, zone_index: int):
        self._get_zone(zone_index).enable()

    def disable_zone(self, zone_index: int):
        self._get_zone(zone_index).disable()

    def enable_all_zones(self):
        for zone in self.thermal_zones:
            zone.enable()

    def disable_all_zones(self):
        for zone in self.thermal_zones:
            zone.disable()

    # ============================================================== flow control

    def set_flow(self, sccm: float) -> bool:
        """Set the MFC flow rate.  Returns False if no MFC is configured."""
        if self.flow_controller is None:
            log.warning("set_flow called but no MFC is configured")
            return False
        return self.flow_controller.set_flow(sccm)

    # ================================================================== status

    def get_status(self) -> Dict:
        """Return a snapshot of all current readings and states."""
        zones = [z.status() for z in self.thermal_zones]
        flow_data = {}
        if self.flow_controller:
            flow_data = self.flow_controller.read()

        return {
            'pressure_torr': self.pressure_sensor.last_value,
            'thermal_zones': zones,
            'flow': flow_data,
            'safety_fault': self._safety.fault_active,
            'safety_fault_reason': self._safety.fault_reason,
        }

    def get_recent_log(self, n: int = 500) -> list:
        return self._logger.get_recent(n)

    # ================================================================ private

    def _get_zone(self, index: int) -> ThermalZone:
        if not 0 <= index < len(self.thermal_zones):
            raise IndexError(f"Zone index {index} out of range (0–{len(self.thermal_zones)-1})")
        return self.thermal_zones[index]

    def _register_safety_conditions(self):
        safety = self._safety
        cfg = self.cfg.safety

        # Pressure interlock
        safety.add_condition(
            'pressure_limit',
            pressure_below(self.pressure_sensor, cfg.max_pressure_torr),
            retries=cfg.pressure_fault_retries,
        )

        # Per-zone temperature interlocks
        for i, zone in enumerate(self.thermal_zones):
            safety.add_condition(
                f'temp_zone{i}_limit',
                temperature_in_range(zone, cfg.min_temperature_c, cfg.max_temperature_c),
                retries=2,
            )

        # Emergency shutdown on any fault
        safety.add_shutdown_action(self.emergency_shutdown)

    def _sensor_loop(self):
        """Reads all serial sensors and logs data at the configured interval."""
        interval = self.cfg.sensor_poll_interval_s
        while not self._stop_event.is_set():
            start = time.monotonic()

            pressure = self.pressure_sensor.read()
            tc_readings = self.thermocouple.read_all() if self.thermocouple else []

            row: Dict = {'pressure_torr': pressure}
            for i, temp in enumerate(tc_readings):
                row[f"temp_zone{i}_c"] = temp

            if self.flow_controller:
                flow_data = self.flow_controller.read()
                row['flow_sccm'] = flow_data.get('flow_sccm', float('nan'))
                row['flow_setpoint_sccm'] = flow_data.get('setpoint_sccm', float('nan'))

            self._logger.log(row)

            elapsed = time.monotonic() - start
            sleep_time = max(0.0, interval - elapsed)
            self._stop_event.wait(sleep_time)

    def _control_loop(self):
        """Applies bang-bang thermal control at the configured interval."""
        interval = self.cfg.control_loop_interval_s
        while not self._stop_event.is_set():
            start = time.monotonic()

            if self._safety.fault_active:
                # Do not attempt control while a fault is latched
                self._stop_event.wait(interval)
                continue

            # Get latest temperature readings for each zone
            tc_readings = (
                self.thermocouple.last_readings
                if self.thermocouple
                else [float('nan')] * len(self.thermal_zones)
            )

            for i, zone in enumerate(self.thermal_zones):
                temp = tc_readings[i] if i < len(tc_readings) else float('nan')
                zone.update(temp)

            elapsed = time.monotonic() - start
            sleep_time = max(0.0, interval - elapsed)
            self._stop_event.wait(sleep_time)
