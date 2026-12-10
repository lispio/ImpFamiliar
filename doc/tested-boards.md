# ImpFamiliar — tested boards

*[Wersja polska](tested-boards.pl.md)*

The boards ImpFamiliar has been checked with, by hand, on real hardware. The tests on a PC (`python -m pytest`)
use virtual ports: they cannot show how a real board behaves.

| Board | USB connection | Type in familiar | What was checked | familiar version, date | Status | Additional comments |
|---|---|---|---|---|---|---|
| Seeed XIAO ESP32-C6 | built-in USB JTAG/serial (`303a:1001`) | `id = "usb-serial"`, `reset = "rts"` | list, add, role, monitor, `--reset`, flash, monitor-decode; builds and tests through `familiar run`. Not checked: `flash-erase`, `board identify`, a port used by another program, a board unplugged during the monitor, `doctor` without access to the port | 0.0.1, 2026-12-09 | partly tested | Found and fixed while checking: `familiar board monitor` restarted the board when it opened the port (DTR was turned off before RTS). |
| Seeed XIAO ESP32-C6, the TUI | built-in USB JTAG/serial (`303a:1001`) | as above | In the TUI, with two boards at once: Add board (`a`) with a role, the monitor (`m`) of both boards at the same time, the monitor with a restart (`M`: the warning and the question first), a build, flash (the warning and the question first), a flash and a monitor of each board at the same time in tiles, a board unplugged during the monitor (`monitor: xiao-1 (role sample) went away (disconnected)`), `q` while a monitor runs (it says what runs and asks), a flash on a board whose monitor runs in the TUI (the question says the monitor uses the port; after a yes the monitor stops and the flash runs in its own tab) | 0.0.2, 2026-12-09 | partly tested | |
| Seeed XIAO ESP32-C6, roles | built-in USB JTAG/serial (`303a:1001`) | as above | In the command line and the TUI: `familiar role add`, `role help`, `role remove`, `role list` and the menu Roles; an extra role (`board role --add-extra`, `--remove-extra`, Extra roles in the details of a board); a flash and a monitor with `--role ROLE --extra` on a board with it as an extra role; no warning when the build is for an extra role of the board; `+ new role` in Set role and Add board | 0.0.3, 2026-12-10 | partly tested | |

**Status:**

- **tested:** checked by hand on a real board; the column *What was checked* says what.
- **partly tested:** some functions checked; the column *What was checked* says which.
- **checking in progress:** the checks have started and are not finished: nothing here is confirmed yet.

Boards of other makers (e.g. Nordic, STM32) are not checked. A board with several serial ports, or with none, is
not handled as one board.
