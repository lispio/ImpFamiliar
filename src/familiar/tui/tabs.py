# SPDX-License-Identifier: Apache-2.0
"""The tabs of the TUI: each one a group of outputs, shown as tiles. The first, 0: Main, has the panels above its
outputs and is always there; the others have the whole window and go with their last output. There are no tabs in a tab.
A tab may show a view instead (familiar.tui.view, [tui] views_in_tab): then it has no outputs, and goes when the view
is closed.

A tab is named in the top bar (familiar.tui.menu) with a dot: something runs in it, or something failed.
"""

from textual.containers import Grid

from .output import Tile

MAX_TABS = 10  # 0 to 9: the keys that show them
TILE_LINES = 8  # a tile is never lower: with more tiles than that, they scroll
FAILED = ("failed", "error", "disconnected")  # states of an Output; one that the user stopped did not fail


class Tiles(Grid):
    """The outputs of a tab in two columns; the last one of an odd number, so also a single one, is as wide as both."""

    DEFAULT_CSS = """
    Tiles { grid-size: 2; grid-gutter: 0 1; height: 1fr; overflow-y: auto; }
    Tiles .wide { column-span: 2; }
    """

    def __init__(self):
        super().__init__()
        self.alone = None  # the Output that has all the place (zoom), or None

    def on_resize(self):
        self.place()

    def place(self):
        """Which tiles are shown, and how high: as high as there is place for, or TILE_LINES."""
        tiles = list(self.query(Tile))
        shown = [tile for tile in tiles if self.alone in (None, tile.output)]
        for tile in tiles:
            tile.display = tile in shown
            tile.set_class(tile is shown[-1] and len(shown) % 2 == 1, "wide")
        rows = (len(shown) + 1) // 2
        self.styles.grid_rows = "1fr" if rows * TILE_LINES <= self.size.height else str(TILE_LINES)

    def tile(self, output):
        """The Tile of output, or None: it gets one when its tab is shown."""
        return next((tile for tile in self.query(Tile) if tile.output is output), None)

    async def fill(self, outputs):
        """A Tile for each of outputs that has none yet."""
        missing = [Tile(output) for output in outputs if self.tile(output) is None]
        if missing:
            await self.mount(*missing)


class Tab:
    """A tab: its number (the key that shows it), its name, its outputs in the order they came, and their Tiles.
    made_for: the pipeline it was opened for, whose runs come to it also under another name; None: the user made it.
    view: the view it shows instead of outputs, or None."""

    def __init__(self, number, name, made_for=None):
        self.number, self.name, self.made_for = number, name, made_for
        self.view = None
        self.outputs = []
        self.selected = None  # the Output of the tile chosen
        self.alert = False  # something failed in it while another tab was shown
        self.tiles = Tiles()

    @property
    def title(self):
        """Its number and its name, as the user sees them: "1: monitors", or "1:" without a name."""
        return f"{self.number}: {self.name}".rstrip()

    @property
    def dot(self):
        """What its dot says: "failed", "running", or None (no dot)."""
        if any(output.state in FAILED for output in self.outputs):
            return "failed"
        return "running" if any(output.active for output in self.outputs) else None
