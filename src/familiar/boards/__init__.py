# SPDX-License-Identifier: Apache-2.0
"""Boards: their types, the user's collection and the ports they are connected to.

Board types say how familiar recognises a board and where its identifier comes from. They are written by the
user in ~/.config/familiar/board-types.toml, and a project may bring its own in its configuration ([[types]]);
the same name in both is an error.

    [[types]]
    name = "esp32c6-usb"
    help = "ESP32-C6, built-in USB JTAG/serial"
    vid = "303a"                    # USB vendor and product ID (hex), as lsusb shows them
    pid = "1001"
    id = "usb-serial"               # the board presents itself: its identifier is the USB serial number
    # id = "ask"                    # it does not (e.g. CH340): familiar asks which board of the collection it is
    id_hint = "esptool.py --port {port} read_mac"            # how the user reads the identifier
    read_id = ["esptool.py", "--port", "{port}", "read_mac"] # what familiar board identify runs
    read_id_resets = true           # reading it resets the board (default: true)
    reset = "rts"                   # how familiar board monitor --reset restarts it: "rts" (familiar pulses
                                    # the RTS line, as esptool does), or a command: ["picotool", "reboot", "-f"]
    monitor_port = "04"             # for a board with several ports: the one the monitor opens
    serial_port = false             # a board without one, e.g. an ST-LINK/V2: found by its USB IDs, no monitor

The collection is the user's boards, one list for every project: ~/.config/familiar/boards.toml, written by
familiar (familiar board add, rename, remove, note, port, link, unlink), readable only by the user:

    [[boards]]
    name = "nexus-desk"             # the name the user gives; the logs use only this name
    type = "esp32c6-usb"
    id = "..."                      # the identifier: a USB serial number, a MAC address, ...
    note = "loose USB socket"       # optional: the user's short note (one line); never in the log
    monitor_port = "04"             # optional: the port the monitor opens; goes before the one of its type
    port_names = { "04" = "logs" }  # optional: the user's names for its ports
    links = [ { name = "usb", vid = "303a", pid = "1001", id = "..." } ]   # optional: its other USB devices

The role of a board (what it is in one project) is kept in the profile ([roles]), see familiar.config.profiles.
A board is never recognised by the USB socket it is in: the same board may be in any socket.

A board may have several ports: the ports of one USB device are one board (by_device), e.g. the J-Link of a Nordic
board. The name of a port (/dev/ttyACM0) changes; the number of its USB interface ("00", "02") does not.
A board may also have no serial port: then its Port is only the place of its USB device ("usb:3-6.2", has_port False).

A board is known by its main USB device. The user may link other ones with it, once (links): the second cable of a
board, or a USB-UART adapter on its pins. Their ports are ports of the board, with the name of the link before the
number ("usb/00"). What a processor with its own USB says of itself depends on its program, so one link may have several
entries with the same name: the same socket as different programs show it. Two connected devices that fit the same link
cannot be told apart: then neither is taken for it.

The modules: catalog (the board types and the roles), inventory (the collection), usb (the boards connected now),
pick (which board a command works on), ports (who holds a port) and monitor (reading a serial port).
"""
