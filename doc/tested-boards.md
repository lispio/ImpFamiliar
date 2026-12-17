# ImpFamiliar — tested boards

*[Wersja polska](tested-boards.pl.md)*

The boards ImpFamiliar has been checked with, by hand, on real hardware. The tests on a PC (`python -m pytest`)
use virtual ports: they cannot show how a real board behaves.

| Board | USB connection | Type in familiar | What was checked | familiar version, date | Status | Additional comments |
|---|---|---|---|---|---|---|
| Seeed XIAO ESP32-C6 | built-in USB JTAG/serial (`303a:1001`) | `id = "usb-serial"`, `reset = "rts"` | list, add, role, monitor, `--reset`, flash, monitor-decode; builds and tests through `familiar run`. Not checked: `flash-erase`, `board identify`, a port used by another program, a board unplugged during the monitor, `doctor` without access to the port | 0.0.1, 2026-12-09 | partly tested | Found and fixed while checking: `familiar board monitor` restarted the board when it opened the port (DTR was turned off before RTS). |
| Seeed XIAO ESP32-C6, the TUI | built-in USB JTAG/serial (`303a:1001`) | as above | In the TUI, with two boards at once: Add board (`a`) with a role, the monitor (`m`) of both boards at the same time, the monitor with a restart (`M`: the warning and the question first), a build, flash (the warning and the question first), a flash and a monitor of each board at the same time in tiles, a board unplugged during the monitor (`monitor: xiao-1 (role sample) went away (disconnected)`), `q` while a monitor runs (it says what runs and asks), a flash on a board whose monitor runs in the TUI (the question says the monitor uses the port; after a yes the monitor stops and the flash runs in its own tab) | 0.0.2, 2026-12-09 | partly tested | |
| Seeed XIAO ESP32-C6, roles | built-in USB JTAG/serial (`303a:1001`) | as above | In the command line and the TUI: `familiar role add`, `role help`, `role remove`, `role list` and the menu Roles; an extra role (`board role --add-extra`, `--remove-extra`, Extra roles in the details of a board); a flash and a monitor with `--role ROLE --extra` on a board with it as an extra role; no warning when the build is for an extra role of the board; `+ new role` in Set role and Add board | 0.0.3, 2026-12-10 | partly tested | |
| ESP32-S3-DevKitC-1 (N16R8) | the socket COM (`1a86:55d3`), and the socket USB of the processor itself (`303a:1001`) linked with it | `id = "usb-serial"`, `monitor_port = "00"` | both cables as one board (`board link`, `unlink`), one of them taken out, other sockets of the computer; flash with esptool, monitor. Not checked: `--reset` | 0.0.4, 2026-12-17 | partly tested | A hub that turns off only the power leaves the board in the list: take the cable out. |
| Nordic nRF5340 DK | its J-Link (`1366:1065`), three serial ports | `id = "usb-serial"`, `monitor_port = "04"` | three ports as one board, `board port`, another socket of the computer; flash through J-Link with `--dev-id {probe}`, also with a second J-Link connected; monitor. Not checked: `--reset` | 0.0.4, 2026-12-17 | partly tested | The application core writes to port 04. |
| Nordic nRF52840 DK | its J-Link (`1366:1025`) | `id = "usb-serial"` | flash through J-Link with `--dev-id {probe}`, also with a second J-Link connected; monitor. Not checked: `--reset` | 0.0.4, 2026-12-17 | partly tested | |
| STM32F429I-DISCO | its ST-LINK/V2 (`0483:3748`), no serial port | `id = "usb-serial"`, `serial_port = false` | in the list without a port, another socket of the computer; flash through OpenOCD with the number of the programmer (`{probe}`) | 0.0.4, 2026-12-17 | partly tested | `Failed to read memory` may come at the end of a flash that worked. No monitor: the board has no serial port. |

All these boards and a XIAO ESP32-C6 were also connected at once: the pipeline `all` of
[examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) built, flashed and watched them, each with its own
program.

**Status:**

- **tested:** checked by hand on a real board; the column *What was checked* says what.
- **partly tested:** some functions checked; the column *What was checked* says which.
- **checking in progress:** the checks have started and are not finished: nothing here is confirmed yet.

Not checked on real hardware: a USB-UART adapter linked with a board, and a board with a USB-serial chip without a serial
number (e.g. CH340).
