"""
Serial device drivers for the pilot reactor.

Devices supported:
  PressureSensor        — reads a floating-point pressure value (Torr) from a
                          serial line (compatible with the existing p_read.py sensor).
  MassFlowController    — reads flow rate and sends set-point commands using the
                          common ASCII protocol shared by many MFC vendors
                          (Brooks, Alicat, Bronkhorst "lite" mode).
  ThermocoupleReader    — reads one or more thermocouple channels from a serial
                          multi-channel temperature transmitter.

Each class:
  - Opens/closes its own serial port on demand (no persistent open connection).
  - Returns float('nan') on read failure so callers can distinguish a bad
    reading from zero without raising exceptions.
  - Exposes a `connected` property that does a quick port-open test.
"""

import time
import logging
from typing import Dict, List, Optional

import serial

from .config import SerialDeviceConfig

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _open_port(cfg: SerialDeviceConfig) -> serial.Serial:
    return serial.Serial(
        cfg.port,
        baudrate=cfg.baudrate,
        timeout=cfg.timeout,
    )


def _decode_line(raw: bytes) -> str:
    return raw.decode(errors='ignore').strip()


# ---------------------------------------------------------------------------
# Pressure Sensor
# ---------------------------------------------------------------------------

class PressureSensor:
    """
    Reads pressure (Torr) from a serial sensor that continuously streams
    one ASCII floating-point value per line at the configured baud rate.

    This matches the behaviour of the sensor in the existing p_read.py.
    """

    def __init__(self, cfg: SerialDeviceConfig):
        self.cfg = cfg
        self._last_value: float = float('nan')

    # ------------------------------------------------------------------ public

    @property
    def name(self) -> str:
        return self.cfg.name

    @property
    def connected(self) -> bool:
        try:
            with _open_port(self.cfg):
                return True
        except serial.SerialException:
            return False

    def read(self) -> float:
        """Return latest pressure in Torr, or nan on failure."""
        try:
            with _open_port(self.cfg) as ser:
                value = self._read_once(ser)
        except serial.SerialException as exc:
            log.warning("%s: serial error – %s", self.cfg.name, exc)
            return float('nan')

        self._last_value = value
        return value

    @property
    def last_value(self) -> float:
        return self._last_value

    # ----------------------------------------------------------------- private

    def _read_once(self, ser: serial.Serial) -> float:
        raw = ser.readline()
        # Skip empty or garbled lines and retry once
        if raw in (b'\r\n', b'_---. \r\n', b''):
            time.sleep(0.05)
            raw = ser.readline()
        line = _decode_line(raw)
        try:
            return float(line)
        except ValueError:
            time.sleep(0.05)
            raw = ser.readline()
            line = _decode_line(raw)
            return float(line)   # Let ValueError propagate as nan at call site


# ---------------------------------------------------------------------------
# Mass Flow Controller
# ---------------------------------------------------------------------------

class MassFlowController:
    """
    ASCII-protocol MFC driver (Alicat / Brooks / Bronkhorst lite-mode subset).

    Expected serial response format (comma-separated):
        <address> <pressure> <temperature> <volumetric_flow> <mass_flow> <setpoint> <gas_name>
    e.g.: "A  14.70  23.52   100.00   100.00   100.00 Air"

    Set-point command format:
        "AS<setpoint>\\r"   →  e.g. "AS050.00\\r"
    """

    # Column indices in the status response
    _IDX_FLOW = 4       # mass flow (SCCM)
    _IDX_SETPOINT = 5
    _IDX_PRESSURE = 1
    _IDX_TEMP = 2

    def __init__(self, cfg: SerialDeviceConfig, address: str = 'A'):
        self.cfg = cfg
        self.address = address
        self._last_flow: float = float('nan')
        self._last_setpoint: float = float('nan')

    @property
    def name(self) -> str:
        return self.cfg.name

    @property
    def connected(self) -> bool:
        try:
            with _open_port(self.cfg):
                return True
        except serial.SerialException:
            return False

    def read(self) -> Dict[str, float]:
        """
        Poll the MFC and return a dict with keys:
            flow_sccm, setpoint_sccm, pressure_psia, temperature_c
        All values are nan on failure.
        """
        result = {
            'flow_sccm': float('nan'),
            'setpoint_sccm': float('nan'),
            'pressure_psia': float('nan'),
            'temperature_c': float('nan'),
        }
        try:
            with _open_port(self.cfg) as ser:
                ser.write(f"{self.address}\r".encode())
                time.sleep(0.05)
                raw = ser.readline()
                line = _decode_line(raw)
                parts = line.split()
                if len(parts) >= 6:
                    result['pressure_psia'] = float(parts[self._IDX_PRESSURE])
                    result['temperature_c'] = float(parts[self._IDX_TEMP])
                    result['flow_sccm'] = float(parts[self._IDX_FLOW])
                    result['setpoint_sccm'] = float(parts[self._IDX_SETPOINT])
                    self._last_flow = result['flow_sccm']
                    self._last_setpoint = result['setpoint_sccm']
        except (serial.SerialException, ValueError, IndexError) as exc:
            log.warning("%s: read error – %s", self.cfg.name, exc)
        return result

    def set_flow(self, sccm: float) -> bool:
        """Send a new set-point to the MFC.  Returns True on success."""
        cmd = f"{self.address}S{sccm:07.2f}\r".encode()
        try:
            with _open_port(self.cfg) as ser:
                ser.write(cmd)
                time.sleep(0.05)
            log.info("%s: set flow → %.2f sccm", self.cfg.name, sccm)
            return True
        except serial.SerialException as exc:
            log.error("%s: set_flow failed – %s", self.cfg.name, exc)
            return False

    @property
    def last_flow(self) -> float:
        return self._last_flow


# ---------------------------------------------------------------------------
# Thermocouple Reader
# ---------------------------------------------------------------------------

class ThermocoupleReader:
    """
    Multi-channel thermocouple transmitter (serial ASCII).

    Expected response: one temperature value per line, for each channel in
    sequence, OR a comma-separated list on a single line:
        "23.5,24.1,23.8,24.0\\r\\n"

    The driver attempts both formats and falls back gracefully.
    """

    def __init__(self, cfg: SerialDeviceConfig, num_channels: int = 4):
        self.cfg = cfg
        self.num_channels = num_channels
        self._last_readings: List[float] = [float('nan')] * num_channels

    @property
    def name(self) -> str:
        return self.cfg.name

    @property
    def connected(self) -> bool:
        try:
            with _open_port(self.cfg):
                return True
        except serial.SerialException:
            return False

    def read_all(self) -> List[float]:
        """
        Return a list of temperatures (°C), one per channel.
        Missing or failed channels are nan.
        """
        readings = [float('nan')] * self.num_channels
        try:
            with _open_port(self.cfg) as ser:
                ser.write(b'R\r')          # 'R' = read-all command (common convention)
                time.sleep(0.05)
                raw = ser.readline()
                line = _decode_line(raw)
                # Try comma-separated single-line format first
                if ',' in line:
                    parts = line.split(',')
                    for i, p in enumerate(parts[:self.num_channels]):
                        try:
                            readings[i] = float(p.strip())
                        except ValueError:
                            pass
                else:
                    # One-value-per-line format
                    try:
                        readings[0] = float(line)
                    except ValueError:
                        pass
                    for i in range(1, self.num_channels):
                        raw = ser.readline()
                        try:
                            readings[i] = float(_decode_line(raw))
                        except ValueError:
                            pass
        except serial.SerialException as exc:
            log.warning("%s: read error – %s", self.cfg.name, exc)

        self._last_readings = readings
        return readings

    def read_channel(self, channel: int) -> float:
        """Read a single channel (0-indexed). Returns nan on failure."""
        readings = self.read_all()
        if 0 <= channel < len(readings):
            return readings[channel]
        return float('nan')

    @property
    def last_readings(self) -> List[float]:
        return list(self._last_readings)
