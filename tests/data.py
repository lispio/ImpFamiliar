# SPDX-License-Identifier: Apache-2.0
"""The data that several test files use: ports put in place of the real ones, and a project with commands to run."""

from familiar import boards

ESP_ID = "AA:BB:CC:00:00:01"
ESP = boards.Port("/dev/ttyACM0", "303a", "1001", ESP_ID, "Espressif")
ESP2 = boards.Port("/dev/ttyACM1", "303a", "1001", "AA:BB:CC:00:00:02", "Espressif")
CH = boards.Port("/dev/ttyUSB0", "1a86", "7523", None, "QinHeng")
# One board with three ports: the J-Link of a Nordic board. Its serial number is the same on every port.
JLINK = [boards.Port(f"/dev/ttyACM{n}", "1366", "1065", "000960000001", "SEGGER", interface, "3-6.2")
         for n, interface in ((3, "00"), (4, "02"), (5, "04"))]

RUN_PROJECT = '''[familiar]
format = "v1"

[[variants.app]]
name = "small"
help = "the small one"
role = "nexus"

[[variants.app]]
name = "big"
role = "node"

[[commands]]
name = "build"
variant = "app"
output = "{builds}/{app.name}"
run = ["true"]

[[commands]]
name = "flash"
variant = "app"
needs = "{builds}/{app.name}/image.bin"
board = true
interrupts = "The board restarts."
run = ["sh", "-c", 'echo "flashed $0" > flashed.txt', "{port}"]

[[commands]]
name = "hello"
run = ["sh", "-c", "echo hello > hello.txt"]

[[commands]]
name = "two"
steps = [["true"], ["false"]]

[[commands]]
name = "say"
args = true
run = ["echo"]

[[types]]
name = "esp32c6-usb"
vid = "303a"
pid = "1001"
id = "usb-serial"

[[roles]]
name = "nexus"

[[roles]]
name = "node"
'''
