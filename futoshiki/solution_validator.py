"""Independent checker for a finished Futoshiki grid.

This module deliberately shares NO code with the solvers. It reads only
the puzzle definition and the grid, so a bug inside a solver cannot hide
itself by also corrupting the check: a displayed grid on its own is not
sufficient evidence of correctness.
"""

from dataclasses import dataclass, field

from futoshiki.puzzle_model import FutoshikiPuzzle, Grid, format_cell


@dataclass
class ValidationReport:
    """The outcome of checking one grid.

    Attributes:
        problems: Every rule violation found. Empty means valid.
    """

    problems: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """Return True when no rule was broken."""
        return not self.problems


def validate_solution(
    puzzle: FutoshikiPuzzle, grid: Grid | None
) -> ValidationReport:
    """Check completeness, ranges, rows, columns, givens and inequalities."""
    report = ValidationReport()
    if grid is None:
        report.problems.append("No grid was supplied.")
        return report
    if not _has_correct_shape(puzzle.size, grid, report):
        return report

    _check_completeness_and_ranges(puzzle, grid, report)
    _check_row_uniqueness(puzzle, grid, report)
    _check_column_uniqueness(puzzle, grid, report)
    _check_fixed_values(puzzle, grid, report)
    _check_inequalities(puzzle, grid, report)
    return report


def _has_correct_shape(
    size: int, grid: Grid, report: ValidationReport
) -> bool:
    """Confirm the grid is exactly N rows of N entries."""
    if len(grid) != size or any(len(row) != size for row in grid):
        report.problems.append(
            f"Grid is not {size} by {size}; nothing else can be checked."
        )
        return False
    return True


def _check_completeness_and_ranges(
    puzzle: FutoshikiPuzzle, grid: Grid, report: ValidationReport
) -> None:
    """Every cell must hold an integer from 1 to N."""
    for row, column in puzzle.all_cells():
        value = grid[row][column]
        cell_text = format_cell((row, column))
        # bool is a subclass of int in Python, so exclude it explicitly.
        if not isinstance(value, int) or isinstance(value, bool):
            report.problems.append(f"Cell {cell_text} is empty or not an int.")
        elif not 1 <= value <= puzzle.size:
            report.problems.append(
                f"Cell {cell_text} holds {value}, outside 1..{puzzle.size}."
            )


def _check_row_uniqueness(
    puzzle: FutoshikiPuzzle, grid: Grid, report: ValidationReport
) -> None:
    """No value may repeat within a row."""
    for row in range(puzzle.size):
        values = grid[row]
        for value in sorted(set(values), key=str):
            if values.count(value) > 1:
                report.problems.append(
                    f"Row {row + 1} contains {value} "
                    f"{values.count(value)} times."
                )


def _check_column_uniqueness(
    puzzle: FutoshikiPuzzle, grid: Grid, report: ValidationReport
) -> None:
    """No value may repeat within a column."""
    for column in range(puzzle.size):
        values = [grid[row][column] for row in range(puzzle.size)]
        for value in sorted(set(values), key=str):
            if values.count(value) > 1:
                report.problems.append(
                    f"Column {column + 1} contains {value} "
                    f"{values.count(value)} times."
                )


def _check_fixed_values(
    puzzle: FutoshikiPuzzle, grid: Grid, report: ValidationReport
) -> None:
    """Every given must be unchanged."""
    for (row, column), given_value in puzzle.givens.items():
        if grid[row][column] != given_value:
            report.problems.append(
                f"Given at {format_cell((row, column))} should be "
                f"{given_value} but the grid holds {grid[row][column]}."
            )


def _check_inequalities(
    puzzle: FutoshikiPuzzle, grid: Grid, report: ValidationReport
) -> None:
    """Every clue's smaller cell must hold the smaller value."""
    for clue in puzzle.inequalities:
        smaller_value = grid[clue.smaller_cell[0]][clue.smaller_cell[1]]
        larger_value = grid[clue.larger_cell[0]][clue.larger_cell[1]]
        try:
            satisfied = clue.is_satisfied_by(smaller_value, larger_value)
        except TypeError:
            satisfied = False  # Empty cell already reported above.
        if not satisfied:
            report.problems.append(
                f"Clue {format_cell(clue.smaller_cell)} < "
                f"{format_cell(clue.larger_cell)} is broken "
                f"({smaller_value} vs {larger_value})."
            )
