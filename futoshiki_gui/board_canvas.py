"""The puzzle board: an N by N grid with inequality clues between cells.

Layout
------
Cells are squares separated by gaps that hold the clue chevrons.

The board redraws itself from scratch whenever the window is resized.
"""

import tkinter as tk
from collections.abc import Callable

from futoshiki.puzzle_model import Cell, FutoshikiPuzzle, Grid, InequalityClue

GAP_TO_CELL_RATIO = 0.45  # Gap width as a share of the cell w.
BOARD_MARGIN_PIXELS = 24
VALUE_FONT_RATIO = 0.48  # Digit height as a share of the cell w
CHEVRON_LENGTH_RATIO = 0.32  # Chevron depth as a share of the gap.
CHEVRON_SPREAD_RATIO = 0.16  # Half the opening, per cell w.
EMPTY_VALUE = 0

LIGHT_PALETTE = {
    "background": "#f4f1ea",
    "cell_fill": "#ffffff",
    "given_fill": "#e3ded2",
    "cell_outline": "#3d3a35",
    "given_text": "#1c1b19",
    "solved_text": "#1f6feb",
    "clue": "#b3261e",
    "placeholder": "#7a756b",
}


Palette = dict[str, str]


def light_palette() -> Palette:
    """Default palette provider"""
    return LIGHT_PALETTE


class PuzzleBoardCanvas(tk.Canvas):
    """Draws the puzzle and keeps solver values visually distinct.
    """

    def __init__(
        self,
        master,
        palette_provider: Callable[[], Palette] = light_palette,
        **canvas_options,
    ) -> None:
        super().__init__(master, highlightthickness=0, **canvas_options)
        self._palette_provider = palette_provider
        self._puzzle: FutoshikiPuzzle | None = None
        self._solution_grid: Grid | None = None
        self._placeholder_text = "Load a puzzle file to begin."
        self.bind("<Configure>", self._on_resize)

    # ------------------------------------------------------------------
    # Public interface used by the main window
    # ------------------------------------------------------------------

    def show_puzzle(self, puzzle: FutoshikiPuzzle) -> None:
        """Display a freshly loaded puzzle with only its givens."""
        self._puzzle = puzzle
        self._solution_grid = None
        self.redraw()

    def show_solution(self, solution_grid: Grid) -> None:
        """Fill the empty cells with the solvers values."""
        self._solution_grid = solution_grid
        self.redraw()

    def clear_solution(self) -> None:
        """Remove solver values, leaving the givens."""
        self._solution_grid = None
        self.redraw()

    def clear_puzzle(self, placeholder_text: str) -> None:
        """Remove the puzzle and show a message."""
        self._puzzle = None
        self._solution_grid = None
        self._placeholder_text = placeholder_text
        self.redraw()

    def redraw(self) -> None:
        """Redo the whole board in the theme."""
        palette = self._palette_provider()
        self.delete("all")
        self.configure(background=palette["background"])
        if self._puzzle is None:
            self._draw_placeholder(palette)
            return

        geometry = self._compute_geometry(self._puzzle.size)
        if geometry is None:
            return  # Window not laid out yet.
        for cell in self._puzzle.all_cells():
            self._draw_cell(cell, geometry, palette)
        for clue in self._puzzle.inequalities:
            self._draw_clue(clue, geometry, palette)

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------

    def _compute_geometry(self, size: int) -> dict[str, float] | None:
        """Work out cell size, gap and top left origin for the board."""
        width = self.winfo_width()
        height = self.winfo_height()
        usable = min(width, height) - 2 * BOARD_MARGIN_PIXELS
        if usable <= 0:
            return None

        # The board spans N cells plus N-1 gaps.
        width_in_cells = size + (size - 1) * GAP_TO_CELL_RATIO
        cell_size = usable / width_in_cells
        gap_size = cell_size * GAP_TO_CELL_RATIO
        board_size = cell_size * width_in_cells
        return {
            "cell": cell_size,
            "gap": gap_size,
            "step": cell_size + gap_size,
            "origin_x": (width - board_size) / 2,
            "origin_y": (height - board_size) / 2,
        }

    @staticmethod
    def _cell_top_left(cell: Cell, geometry) -> tuple[float, float]:
        """Returns the pixel position of a cells top left corner."""
        row, column = cell
        return (geometry["origin_x"] + column * geometry["step"],
                geometry["origin_y"] + row * geometry["step"])

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def _draw_placeholder(self, palette) -> None:
        self.create_text(
            self.winfo_width() / 2, self.winfo_height() / 2,
            text=self._placeholder_text, fill=palette["placeholder"],
            font=("Segoe UI", 14), width=max(self.winfo_width() - 40, 100),
            justify="center",
        )

    def _draw_cell(self, cell: Cell, geometry, palette) -> None:
        left, top = self._cell_top_left(cell, geometry)
        size = geometry["cell"]
        is_given = self._puzzle.is_fixed_cell(cell)

        self.create_rectangle(
            left, top, left + size, top + size,
            fill=palette["given_fill"] if is_given else palette["cell_fill"],
            outline=palette["cell_outline"], width=2,
        )

        value = self._value_to_show(cell)
        if value == EMPTY_VALUE:
            return
        font_size = max(int(size * VALUE_FONT_RATIO), 8)
        self.create_text(
            left + size / 2, top + size / 2, text=str(value),
            fill=palette["given_text"]
            if is_given else palette["solved_text"],
            font=("Segoe UI", -font_size, "bold" if is_given else "normal"),
        )

    def _value_to_show(self, cell: Cell) -> int:
        """Return the given, else the solver's value."""
        if self._puzzle.is_fixed_cell(cell):
            return self._puzzle.givens[cell]
        if self._solution_grid is not None:
            row, column = cell
            return self._solution_grid[row][column]
        return EMPTY_VALUE

    def _draw_clue(self, clue: InequalityClue, geometry, palette) -> None:
        """Draw one chevron in the gap between two adjacent cells."""
        first_cell = min(clue.smaller_cell, clue.larger_cell)  # left/top
        first_is_smaller = first_cell == clue.smaller_cell
        left, top = self._cell_top_left(first_cell, geometry)
        cell_size, gap_size = geometry["cell"], geometry["gap"]
        depth = gap_size * CHEVRON_LENGTH_RATIO
        spread = cell_size * CHEVRON_SPREAD_RATIO

        if clue.is_horizontal():
            centre_x = left + cell_size + gap_size / 2
            centre_y = top + cell_size / 2
            # The point aims at the smaller cell: left "<".
            tip_offset = -depth / 2 if first_is_smaller else depth / 2
            points = (
                centre_x - tip_offset, centre_y - spread,
                centre_x + tip_offset, centre_y,
                centre_x - tip_offset, centre_y + spread,
            )
        else:
            centre_x = left + cell_size / 2
            centre_y = top + cell_size + gap_size / 2
            # The point aims at the smaller cell: up "^".
            tip_offset = -depth / 2 if first_is_smaller else depth / 2
            points = (
                centre_x - spread, centre_y - tip_offset,
                centre_x, centre_y + tip_offset,
                centre_x + spread, centre_y - tip_offset,
            )

        self.create_line(
            *points, fill=palette["clue"],
            width=max(gap_size * 0.09, 2), capstyle="round",
            joinstyle="round",
        )

    def _on_resize(self, _event) -> None:
        self.redraw()
