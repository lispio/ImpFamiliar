# SPDX-License-Identifier: Apache-2.0
"""What every window over the panels has in common."""

from textual.screen import ModalScreen


class Window(ModalScreen):
    """A window that closes once: a double click sends its choice twice, and the second one would close what is under
    the window, or do the same thing again."""

    def dismiss(self, result=None):
        if self.is_active:
            super().dismiss(result)
