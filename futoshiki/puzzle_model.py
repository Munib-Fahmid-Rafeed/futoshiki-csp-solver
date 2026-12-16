"""Data model for a Futoshiki puzzle."""

from dataclasses import dataclass, field

Cell = tuple[int, int]
"""A grid position stored as a zero-based ``(row, column)`` tuple."""

Grid = list[list[int]]
"""A full N by N grid, indexed as ``grid[row][column]``."""


def format_cell(cell: Cell) -> str:
    """Return a cell as the one-based text."""
    row, column = cell
    return f"({row + 1},{column + 1})"


@dataclass(frozen=True)
class InequalityClue:
    """A directed clue meaning value(smaller_cell) < value(larger_cell).

    """

    smaller_cell: Cell
    larger_cell: Cell

    def is_horizontal(self) -> bool:
        """Return True when both cells sit in the same row."""
        return self.smaller_cell[0] == self.larger_cell[0]

    def is_satisfied_by(self, smaller_value: int, larger_value: int) -> bool:
        """Return True when the two values respect this clue."""
        return smaller_value < larger_value


@dataclass
class FutoshikiPuzzle:
    """A validated puzzle, ready to be displayed or solved.

    Attributes:
        size: The grid dimension N.
        givens: Fixed values keyed by zero-based cell.
        inequalities: Every clue in normalised form.
        source_name: The file the puzzle came from.
    """

    size: int
    givens: dict[Cell, int] = field(default_factory=dict)
    inequalities: tuple[InequalityClue, ...] = ()
    source_name: str = ""

    def all_cells(self) -> list[Cell]:
        """Return every cell in row-major order (left to right, top down).
        """
        return [
            (row, column)
            for row in range(self.size)
            for column in range(self.size)
        ]

    def is_fixed_cell(self, cell: Cell) -> bool:
        """Return True when the cell holds a given value.
        """
        return cell in self.givens

    def value_range(self) -> range:
        """Return the legal values 1..N in ascending order.
        """
        return range(1, self.size + 1)

    def empty_grid_with_givens(self) -> Grid:
        """Return a grid holding the givens, with 0 marking empty cells."""
        grid = [[0] * self.size for _ in range(self.size)]
        for (row, column), value in self.givens.items():
            grid[row][column] = value
        return grid
