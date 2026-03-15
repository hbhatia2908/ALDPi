"""
Hardware configuration for the pilot reactor.

Edit the values below to match your physical wiring and serial port assignments.
All GPIO pin numbers use BCM numbering (same convention as existing ALDPi code).
"""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class SerialDeviceConfig:
    """Configuration for a single serial device."""
    port: str           # e.g. '/dev/ttyUSB0'
    baudrate: int       # e.g. 9600
    timeout: float      # seconds
    name: str           # human-readable label


@dataclass
class HeaterZoneConfig:
    """GPIO pin and limits for one heater zone."""
    gpio_pin: int       # BCM pin number
    name: str           # e.g. 'Zone1_Reactor_Body'
    max_duty_cycle: float = 1.0   # 0.0–1.0 (reserved for future PWM use)


@dataclass
class CoolerZoneConfig:
    """GPIO pin configuration for one cooler/fan zone."""
    gpio_pin: int
    name: str


@dataclass
class SafetyConfig:
    """Thresholds that trigger an emergency shutdown."""
    max_pressure_torr: float = 760.0        # Above atmosphere → shut down
    max_temperature_c: float = 400.0        # Maximum allowed zone temperature
    min_temperature_c: float = -10.0        # Below this may indicate sensor fault
    watchdog_interval_s: float = 2.0        # How often the watchdog checks conditions
    pressure_fault_retries: int = 3         # Consecutive bad readings before fault


@dataclass
class ReactorConfig:
    """
    Top-level hardware configuration.

    Defaults reflect a four-zone pilot reactor on a Raspberry Pi
    mirroring the ALDPi pin assignments.  Override any field when
    constructing the object:

        cfg = ReactorConfig(log_dir='/data/reactor')
    """

    # ------------------------------------------------------------------ serial
    pressure_sensor: SerialDeviceConfig = field(default_factory=lambda: SerialDeviceConfig(
        port='/dev/ttyUSB0',
        baudrate=9600,
        timeout=1.0,
        name='Pressure_Sensor',
    ))

    flow_controller: Optional[SerialDeviceConfig] = field(default_factory=lambda: SerialDeviceConfig(
        port='/dev/ttyUSB1',
        baudrate=9600,
        timeout=1.0,
        name='MFC_Main',
    ))

    thermocouple_reader: Optional[SerialDeviceConfig] = field(default_factory=lambda: SerialDeviceConfig(
        port='/dev/ttyUSB2',
        baudrate=9600,
        timeout=1.0,
        name='Thermocouple_Reader',
    ))

    # ---------------------------------------------------------- heater zones
    heater_zones: List[HeaterZoneConfig] = field(default_factory=lambda: [
        HeaterZoneConfig(gpio_pin=16, name='Zone1_ReactorBody'),
        HeaterZoneConfig(gpio_pin=17, name='Zone2_Lid'),
        HeaterZoneConfig(gpio_pin=18, name='Zone3_Inlet'),
        HeaterZoneConfig(gpio_pin=4,  name='Zone4_Outlet'),
    ])

    # ---------------------------------------------------------- cooler zones
    cooler_zones: List[CoolerZoneConfig] = field(default_factory=lambda: [
        CoolerZoneConfig(gpio_pin=22, name='Cooler1_BodyFan'),
        CoolerZoneConfig(gpio_pin=23, name='Cooler2_ElectronicsBay'),
    ])

    # --------------------------------------------------------- general GPIO
    general_ground_pin: int = 27    # Shared low-side ground, kept LOW always

    # --------------------------------------------------------------- logging
    log_dir: str = '/home/pi/pilot_reactor_logs'
    log_interval_s: float = 1.0     # How often data is written to disk

    # --------------------------------------------------------------- safety
    safety: SafetyConfig = field(default_factory=SafetyConfig)

    # --------------------------------------------------------- polling rates
    sensor_poll_interval_s: float = 0.5   # Serial sensor read frequency
    control_loop_interval_s: float = 1.0  # Thermal control update frequency
