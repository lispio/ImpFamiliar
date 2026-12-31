# SPDX-License-Identifier: Apache-2.0
"""The monitor: what a board writes to its serial port, for any board (pyserial).

Read only: nothing is sent to the board. After the port opens, RTS and DTR are turned off in an order that
does not reset boards that use these lines for a reset (e.g. the USB JTAG/serial of ESP32-C6, or auto-reset
circuits).
The board is restarted only when the user asks for it (familiar board monitor --reset): with "rts" after the port
is open, so the monitor shows the start from its first line.
The output goes to the view as it comes; with a save file, every line also goes there with the time of the
computer in front (Zephyr writes the time since the board started).
"""

import termios
import time

from ..common.errors import FamiliarError
from ..common.runner import stamp

READ_TIMEOUT_S = 0.2


def open_port(device, baud):
    """Open the port without a reset. Linux turns DTR and RTS on when it opens a port; they are turned off after
    that, RTS first: DTR off with RTS still on is the reset of ESP32 boards (pyserial would turn DTR off first)."""
    import serial

    try:
        port = serial.serial_for_url(device, do_not_open=True)
        port.baudrate = baud
        port.timeout = READ_TIMEOUT_S
        port.open()
        port.rts = False
        port.dtr = False
    except (OSError, termios.error, ValueError) as e:  # also a port that goes away while it is opened
        raise FamiliarError(f"{device} cannot be opened: {e}") from None
    return port


RESET_PULSE_S = 0.1


def reset_rts(port):
    """Restart the board with the RTS line, as esptool does: RTS holds EN (reset) low for a moment; DTR stays
    off, so the board starts its application, not its bootloader."""
    port.dtr = False
    port.rts = True
    time.sleep(RESET_PULSE_S)
    port.rts = False


def run(port, out, save=None, duration=None, stop=None, pause=None):
    """Read until the time is up ("stopped"), Ctrl+C or a stop from the view (stop, an Event: "interrupted"),
    another action wants the port (pause, an Event: "paused"; None: never) or the board goes away ("disconnected")."""
    import serial

    deadline = time.monotonic() + duration if duration else None
    pending = b""
    status = "stopped"
    try:
        while deadline is None or time.monotonic() < deadline:
            if stop is not None and stop.is_set():
                status = "interrupted"
                break
            if pause is not None and pause.is_set():
                status = "paused"
                break
            data = port.read(4096)
            if not data:
                continue
            out.write(data)
            out.flush()
            if save is not None:
                pending += data
                *lines, pending = pending.split(b"\n")
                for line in lines:
                    save.write(stamp() + b" " + line + b"\n")
                save.flush()
    except KeyboardInterrupt:
        status = "interrupted"
    except serial.SerialException:
        status = "disconnected"
    finally:
        if save is not None and pending:
            save.write(stamp() + b" " + pending + b"\n")
            save.flush()
    return status
