"""
Pilot Reactor — Command-Line Interface
=======================================
Provides an interactive text-based control session for the pilot reactor.
Suitable for headless (SSH) operation or as a backend for a future GUI.

Run:
    python -m pilot_reactor.main [--mock]

Options:
    --mock     Use software-simulated GPIO (for testing without hardware).

Interactive commands (entered at the prompt):
    status                          Print a full system snapshot
    set <zone> <setpoint_c>         Set temperature setpoint for a zone (0-indexed)
    enable <zone|all>               Enable thermal control for zone or all zones
    disable <zone|all>              Disable thermal control
    flow <sccm>                     Set MFC flow rate
    log <n>                         Print the last n log rows
    clear_fault                     Reset a latched safety fault
    shutdown                        Emergency shutdown (all heaters/coolers off)
    quit / exit                     Stop the reactor and exit

Example:
    > set 0 200      # heat Zone0 to 200 °C
    > enable all     # start control on all zones
    > status         # show current readings
"""

import argparse
import json
import logging
import sys
import time

from .config import ReactorConfig
from .reactor_controller import ReactorController

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------

def _print_status(controller: ReactorController):
    status = controller.get_status()

    print("\n--- Reactor Status ---")
    p = status['pressure_torr']
    print(f"  Pressure : {p:.3e} Torr" if not _is_nan(p) else "  Pressure : N/A")

    if status['flow']:
        f = status['flow'].get('flow_sccm', float('nan'))
        sp = status['flow'].get('setpoint_sccm', float('nan'))
        print(f"  Flow     : {f:.2f} sccm  (setpoint {sp:.2f} sccm)")

    print("  Thermal zones:")
    for z in status['thermal_zones']:
        t = z['temperature_c']
        t_str = f"{t:.1f}°C" if not _is_nan(t) else "N/A"
        h = "ON " if z['heater_on'] else "OFF"
        c_str = ""
        if z['cooler_on'] is not None:
            c_str = f"  Cooler: {'ON ' if z['cooler_on'] else 'OFF'}"
        en = "enabled" if z['enabled'] else "disabled"
        print(f"    [{z['zone']:25s}]  T={t_str:8s}  SP={z['setpoint_c']:.1f}°C  "
              f"Heater:{h}{c_str}  ({en})")

    if status['safety_fault']:
        print(f"\n  *** SAFETY FAULT: {status['safety_fault_reason']} ***")
    print()


def _is_nan(v) -> bool:
    import math
    try:
        return math.isnan(v)
    except TypeError:
        return False


def _handle_command(cmd: str, controller: ReactorController) -> bool:
    """Process one command string.  Returns False to exit."""
    parts = cmd.strip().split()
    if not parts:
        return True

    verb = parts[0].lower()

    if verb in ('quit', 'exit'):
        return False

    elif verb == 'status':
        _print_status(controller)

    elif verb == 'set':
        if len(parts) != 3:
            print("Usage: set <zone_index> <setpoint_c>")
        else:
            try:
                idx = int(parts[1])
                sp = float(parts[2])
                controller.set_zone_setpoint(idx, sp)
                print(f"Zone {idx} setpoint → {sp:.1f}°C")
            except (ValueError, IndexError) as e:
                print(f"Error: {e}")

    elif verb == 'enable':
        if len(parts) != 2:
            print("Usage: enable <zone_index|all>")
        elif parts[1].lower() == 'all':
            controller.enable_all_zones()
            print("All zones enabled")
        else:
            try:
                controller.enable_zone(int(parts[1]))
                print(f"Zone {parts[1]} enabled")
            except (ValueError, IndexError) as e:
                print(f"Error: {e}")

    elif verb == 'disable':
        if len(parts) != 2:
            print("Usage: disable <zone_index|all>")
        elif parts[1].lower() == 'all':
            controller.disable_all_zones()
            print("All zones disabled")
        else:
            try:
                controller.disable_zone(int(parts[1]))
                print(f"Zone {parts[1]} disabled")
            except (ValueError, IndexError) as e:
                print(f"Error: {e}")

    elif verb == 'flow':
        if len(parts) != 2:
            print("Usage: flow <sccm>")
        else:
            try:
                sccm = float(parts[1])
                ok = controller.set_flow(sccm)
                print(f"Flow set to {sccm:.2f} sccm" if ok else "Failed to set flow")
            except ValueError:
                print("Invalid flow value")

    elif verb == 'log':
        n = int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 10
        rows = controller.get_recent_log(n)
        for row in rows:
            print(json.dumps(row))

    elif verb == 'clear_fault':
        controller._safety.reset_fault()
        print("Safety fault cleared")

    elif verb == 'shutdown':
        controller.emergency_shutdown()
        print("Emergency shutdown executed – all heaters and coolers OFF")

    else:
        print(f"Unknown command: '{verb}'.  Type 'quit' to exit.")

    return True


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Pilot Reactor CLI")
    parser.add_argument(
        '--mock', action='store_true',
        help="Use mock GPIO (no hardware required)"
    )
    parser.add_argument(
        '--log-dir', default=None,
        help="Override the log directory from ReactorConfig"
    )
    args = parser.parse_args()

    cfg = ReactorConfig()
    if args.log_dir:
        cfg.log_dir = args.log_dir

    controller = ReactorController(config=cfg, mock_gpio=args.mock)

    print("Pilot Reactor Control System")
    print("=" * 40)
    print(f"Log directory : {cfg.log_dir}")
    print(f"Heater zones  : {len(cfg.heater_zones)}")
    print(f"Cooler zones  : {len(cfg.cooler_zones)}")
    print(f"Mock GPIO     : {args.mock}")
    print()
    print("Type 'status' to see current readings, 'quit' to exit.")
    print()

    controller.start()

    try:
        while True:
            try:
                cmd = input("> ")
            except EOFError:
                break
            if not _handle_command(cmd, controller):
                break
    except KeyboardInterrupt:
        print("\nKeyboardInterrupt received")
    finally:
        print("Stopping reactor…")
        controller.stop()
        print("Done.")


if __name__ == '__main__':
    main()
