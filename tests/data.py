# SPDX-License-Identifier: Apache-2.0
"""The data that several test files use: ports put in place of the real ones, and the projects of the tests."""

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


# --- the TUI tests ------------------------------------------------------------------------------------------------

PROJECT = '''[familiar]
format = "v1"

[[commands]]
name = "hello"
help = "say hello"
run = ["echo", "hello"]
'''

ROLES_PROJECT = RUN_PROJECT.replace('name = "nexus"\n', 'name = "nexus"\nhelp = "the hub"\n')
assert ROLES_PROJECT != RUN_PROJECT

RUNS = ROLES_PROJECT + '''
[[commands]]
name = "talk"
run = ["sh", "-c", "echo one; echo two"]

[[commands]]
name = "bad"
run = ["false"]

[[commands]]
name = "long"
run = ["sleep", "30"]
'''

PIPELINES = '''[familiar]
format = "v1"

[project]
name = "work"

[[pipelines]]
name = "good"
help = "two steps [that] work"
steps = [{ run = "talk" }, { run = "talk", save = true }]

[[pipelines]]
name = "broken"
steps = [{ run = "bad" }, { run = "talk" }]

[[pipelines]]
name = "slow"
steps = [{ run = "long" }, { run = "talk" }]

[[pipelines]]
name = "watch"
steps = [{ monitor = true, role = "nexus" }]
'''

GROUPED = """\
[familiar]
format = "v1"

[paths]
scripts = "tools"

[[commands]]
name = "talk"
group = "try"
run = ["echo", "hi"]

[[commands]]
name = "check"
help = "the checks"
run = ["{scripts}/check.sh"]

[[commands]]
name = "long"
group = "try"
run = ["sleep", "1"]
"""

# desk with two USB devices: its own one (ESP) and a linked one, as the two cables of an ESP32-S3.
USB = boards.Port("/dev/ttyACM3", "303a", "4001", "USB-1", "Espressif", "00", "3-2")
