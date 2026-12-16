"""Tests proving the independent validator catches each kind of error."""

import unittest

from futoshiki.puzzle_model import FutoshikiPuzzle, InequalityClue
from futoshiki.solution_validator import validate_solution

# A known good 3x3 solution with one given and one clue.
VALID_GRID = [
    [1, 2, 3],
    [2, 3, 1],
    [3, 1, 2],
]
PUZZLE = FutoshikiPuzzle(
    size=3,
    givens={(0, 0): 1},
    inequalities=(InequalityClue((0, 0), (0, 1)),),  # X(1,1) < X(1,2)
)


def grid_with(row: int, column: int, value) -> list[list]:
    """Return a copy of VALID_GRID with one cell changed."""
    grid = [list(line) for line in VALID_GRID]
    grid[row][column] = value
    return grid


class SolutionValidatorTests(unittest.TestCase):

    def assert_problem(self, grid, expected_fragment: str) -> None:
        report = validate_solution(PUZZLE, grid)
        self.assertFalse(report.is_valid)
        self.assertIn(expected_fragment, "\n".join(report.problems))

    def test_valid_grid_passes(self):
        self.assertTrue(validate_solution(PUZZLE, VALID_GRID).is_valid)

    def test_missing_grid(self):
        self.assert_problem(None, "No grid")

    def test_wrong_shape(self):
        self.assert_problem([[1, 2, 3]], "not 3 by 3")

    def test_incomplete_cell(self):
        self.assert_problem(grid_with(2, 2, None), "empty")

    def test_value_out_of_range(self):
        self.assert_problem(grid_with(2, 2, 7), "outside 1..3")

    def test_row_duplicate(self):
        self.assert_problem(grid_with(1, 0, 3), "Row 2")

    def test_column_duplicate(self):
        self.assert_problem(grid_with(1, 0, 3), "Column 1")

    def test_changed_given(self):
        swapped = [[2, 1, 3], [3, 2, 1], [1, 3, 2]]
        self.assert_problem(swapped, "Given at (1,1)")

    def test_broken_inequality(self):
        puzzle = FutoshikiPuzzle(
            size=3, inequalities=(InequalityClue((0, 1), (0, 0)),)
        )
        report = validate_solution(puzzle, VALID_GRID)
        self.assertIn("is broken", "\n".join(report.problems))


if __name__ == "__main__":
    unittest.main()
