# SPDX-License-Identifier: Apache-2.0
"""What the pipeline tests share: the boards, the project and its pipelines, and what the tests do again and again."""

from familiar import actions
from familiar.boards import usb
from familiar.cli.main import main

ESP = {"vid": "303a", "pid": "1001", "manufacturer": "Espressif"}
DESK = usb.Port("/dev/ttyACM0", serial="AA:00:00:00:00:01", **ESP)
SHELF = usb.Port("/dev/ttyACM1", serial="AA:00:00:00:00:02", **ESP)
UART = usb.Port("/dev/ttyUSB0", "10c4", "ea60", None, "Silicon Labs")

LAB = """\
[familiar]
format = "v1"

[project]
name = "Lab"
pipelines = "pipelines.toml"

[paths]
scripts = "{project}/scripts"

[[types]]
name = "esp"
vid = "303a"
pid = "1001"
id = "usb-serial"
reset = "rts"

[[types]]
name = "uart"
vid = "10c4"
pid = "ea60"
id = "ask"

[[roles]]
name = "node"

[[roles]]
name = "hub"

[[variants.app]]
name = "small"
role = "node"

[[variants.app]]
name = "plain"

[[commands]]
name = "test"
args = true
run = ["echo", "test"]

[[commands]]
name = "build"
variant = "app"
run = ["echo", "build", "{app.name}"]

[[commands]]
name = "flash"
variant = "app"
board = true
run = ["echo", "flash", "{app.name}", "{port}"]

[[commands]]
name = "follow"
endless = true
run = ["echo", "follow"]

[[commands]]
name = "fail"
run = ["sh", "-c", "exit 3"]

[[commands]]
name = "slow"
run = ["sleep", "30"]
"""


HEAD = '[familiar]\nformat = "v1"\n\n[project]\nname = "Lab"\n'


def pipeline(*steps):
    return HEAD + '\n[[pipelines]]\nname = "check"\nhelp = "the whole check"\nsteps = [\n' + "".join(
        f"    {{ {step} }},\n" for step in steps) + "]\n"


FULL = pipeline('run = "test", args = ["-s", "{builds}/one"]', 'run = "build", variant = "small"',
                'run = "flash", variant = "small"',
                'monitor = true, role = "node", reset = true, duration = "20s", save = true',
                'script = "report", args = ["{project}"]')

GROUP = 'parallel = [{ run = "flash", variant = "small" }, { run = "flash", variant = "plain", role = "hub" }]'


def write(home, *steps):
    (home / "work" / "familiar.toml").write_text(LAB)
    (home / "work" / "pipelines.toml").write_text(pipeline(*steps))


def cli(capfd, *argv):
    code = main(list(argv))
    out, err = capfd.readouterr()
    return code, out, err


def plan(ctx):
    return actions.act_pipeline.planning.dry_run(ctx, actions.act_pipeline.planning.plan(ctx, "check"))


def run_it(ctx):
    return actions.act_pipeline.execution.run(ctx, actions.act_pipeline.planning.plan(ctx, "check"))


def trusted(open_ctx, *answers):
    """A context in which both files are trusted: the answers are for what comes after."""
    actions.act_config.trust(open_ctx(), yes=True)
    return open_ctx(*answers)


def output(ctx):
    return ctx.ui.output.getvalue().decode().splitlines()
