"""Load and validate Futoshiki puzzle files.

File format (one-based indices)::

    SIZE
    4
    GIVENS
    1,1,2              <- row, column, value
    INEQUALITIES
    1,2,>,1,3          <- row1, column1, operator, row2, column2

Blank lines and lines starting with ``#`` are ignored. All three headings
must appear in that order, even when a section has no records.

The parser never stops at the first problem it finds. It collects every
problem it can detect, with line numbers, and raises a single
``PuzzleFormatError`` so the GUI can show the user the whole list at once.
"""

import re
from pathlib import Path

from futoshiki.puzzle_model import (
    Cell,
    FutoshikiPuzzle,
    InequalityClue,
    format_cell,
)

SIZE_HEADING = "SIZE"
GIVENS_HEADING = "GIVENS"
INEQUALITIES_HEADING = "INEQUALITIES"
SECTION_HEADINGS = (SIZE_HEADING, GIVENS_HEADING, INEQUALITIES_HEADING)

MINIMUM_PUZZLE_SIZE = 2
MAXIMUM_PUZZLE_SIZE = 9
VALID_OPERATORS = ("<", ">")
COMMENT_PREFIX = "#"

GIVEN_FIELD_COUNT = 3
INEQUALITY_FIELD_COUNT = 5

# A plain optional-minus integer. Python's int() would also accept forms
# such as "+3", "3_0" or full-width digits, which are not valid input here.
INTEGER_PATTERN = re.compile(r"-?[0-9]+")

SourceLine = tuple[int, str]
"""A ``(line_number, stripped_text)`` pair kept for error messages."""


class PuzzleFormatError(ValueError):
    """Raised when a puzzle file cannot be turned into a valid puzzle.

    Attributes:
        problems: One human readable message per problem found.
    """

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("\n".join(problems))


def parse_puzzle_file(file_path: str | Path) -> FutoshikiPuzzle:
    """Read a puzzle file from disk and return a validated puzzle.

    Raises:
        PuzzleFormatError: If the file cannot be read or is invalid.
    """
    path = Path(file_path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise PuzzleFormatError(
            [f"Could not read '{path.name}': {error}"]
        ) from error
    return parse_puzzle_text(text, source_name=path.name)


def parse_puzzle_text(text: str, source_name: str = "") -> FutoshikiPuzzle:
    """Parse puzzle text and return a validated puzzle.

    Raises:
        PuzzleFormatError: If the text is invalid in any way.
    """
    problems: list[str] = []
    section_records = _split_into_sections(text, problems)

    size = _parse_size_section(section_records.get(SIZE_HEADING), problems)
    if size is None:
        # Every remaining check depends on N, so stop here.
        raise PuzzleFormatError(problems)

    givens = _parse_givens_section(
        section_records.get(GIVENS_HEADING, []), size, problems
    )
    inequalities = _parse_inequalities_section(
        section_records.get(INEQUALITIES_HEADING, []), size, problems
    )

    if problems:
        raise PuzzleFormatError(problems)

    return FutoshikiPuzzle(
        size=size,
        givens=givens,
        inequalities=tuple(inequalities),
        source_name=source_name,
    )


# ----------------------------------------------------------------------
# Section splitting
# ----------------------------------------------------------------------

def _split_into_sections(
    text: str, problems: list[str]
) -> dict[str, list[SourceLine]]:
    """Group data lines under their headings and check heading order."""
    section_records: dict[str, list[SourceLine]] = {}
    current_heading: str | None = None
    next_expected_index = 0

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith(COMMENT_PREFIX):
            continue

        heading = line.upper()
        if heading in SECTION_HEADINGS:
            if heading in section_records:
                problems.append(
                    f"Line {line_number}: section '{heading}' appears "
                    f"more than once."
                )
            elif SECTION_HEADINGS.index(heading) != next_expected_index:
                expected = SECTION_HEADINGS[next_expected_index]
                problems.append(
                    f"Line {line_number}: found section '{heading}' but "
                    f"expected '{expected}'. Sections must appear in the "
                    f"order {', '.join(SECTION_HEADINGS)}."
                )
                section_records[heading] = []
                next_expected_index = SECTION_HEADINGS.index(heading) + 1
            else:
                section_records[heading] = []
                next_expected_index += 1
            current_heading = heading
            continue

        if current_heading is None:
            problems.append(
                f"Line {line_number}: '{line}' appears before any section "
                f"heading."
            )
            continue
        section_records[current_heading].append((line_number, line))

    for heading in SECTION_HEADINGS:
        if heading not in section_records:
            problems.append(
                f"Missing required section heading '{heading}'. A section "
                f"may be empty, but its heading must still appear."
            )
    return section_records


# ----------------------------------------------------------------------
# SIZE section
# ----------------------------------------------------------------------

def _parse_size_section(
    records: list[SourceLine] | None, problems: list[str]
) -> int | None:
    """Return N, or None when the SIZE section is unusable."""
    if records is None:
        return None  # Missing heading already reported.
    if len(records) != 1:
        problems.append(
            f"Section 'SIZE' must contain exactly one integer, but it has "
            f"{len(records)} record(s)."
        )
        return None

    line_number, text = records[0]
    size = _parse_integer(text, "SIZE", line_number, problems)
    if size is None:
        return None
    if not MINIMUM_PUZZLE_SIZE <= size <= MAXIMUM_PUZZLE_SIZE:
        problems.append(
            f"Line {line_number}: SIZE {size} is out of range. It must be "
            f"between {MINIMUM_PUZZLE_SIZE} and {MAXIMUM_PUZZLE_SIZE}."
        )
        return None
    return size


# ----------------------------------------------------------------------
# GIVENS section
# ----------------------------------------------------------------------

def _parse_givens_section(
    records: list[SourceLine], size: int, problems: list[str]
) -> dict[Cell, int]:
    """Parse fixed values and reject repeats and row/column duplicates."""
    givens: dict[Cell, int] = {}
    line_of_given: dict[Cell, int] = {}

    for line_number, text in records:
        fields = _split_fields(
            text, GIVEN_FIELD_COUNT, "row,column,value", line_number,
            problems,
        )
        if fields is None:
            continue

        row = _parse_integer(fields[0], "row", line_number, problems)
        column = _parse_integer(fields[1], "column", line_number, problems)
        value = _parse_integer(fields[2], "value", line_number, problems)
        if row is None or column is None or value is None:
            continue

        cell = _to_cell(row, column, size, line_number, problems)
        value_in_range = _check_in_range(
            value, "value", size, line_number, problems
        )
        if cell is None or not value_in_range:
            continue

        if cell in givens:
            problems.append(
                f"Line {line_number}: cell {format_cell(cell)} is given "
                f"more than once (first on line {line_of_given[cell]})."
            )
            continue

        conflict = _find_duplicate_given(cell, value, givens)
        if conflict is not None:
            shared = "row" if conflict[0] == cell[0] else "column"
            problems.append(
                f"Line {line_number}: value {value} at {format_cell(cell)} "
                f"duplicates the given at {format_cell(conflict)} in the "
                f"same {shared} (line {line_of_given[conflict]})."
            )
            continue

        givens[cell] = value
        line_of_given[cell] = line_number
    return givens


def _find_duplicate_given(
    cell: Cell, value: int, givens: dict[Cell, int]
) -> Cell | None:
    """Return a given sharing the row or column with the same value."""
    for other_cell, other_value in givens.items():
        shares_line = other_cell[0] == cell[0] or other_cell[1] == cell[1]
        if shares_line and other_value == value:
            return other_cell
    return None


# ----------------------------------------------------------------------
# INEQUALITIES section
# ----------------------------------------------------------------------

def _parse_inequalities_section(
    records: list[SourceLine], size: int, problems: list[str]
) -> list[InequalityClue]:
    """Parse clues, check operators, adjacency and repeated pairs."""
    clues: list[InequalityClue] = []
    line_of_pair: dict[frozenset[Cell], int] = {}

    for line_number, text in records:
        fields = _split_fields(
            text, INEQUALITY_FIELD_COUNT, "row1,column1,operator,row2,column2",
            line_number, problems,
        )
        if fields is None:
            continue

        first_row = _parse_integer(fields[0], "row1", line_number, problems)
        first_column = _parse_integer(
            fields[1], "column1", line_number, problems
        )
        operator = fields[2]
        second_row = _parse_integer(fields[3], "row2", line_number, problems)
        second_column = _parse_integer(
            fields[4], "column2", line_number, problems
        )

        operator_is_valid = operator in VALID_OPERATORS
        if not operator_is_valid:
            problems.append(
                f"Line {line_number}: invalid operator '{operator}'. Only "
                f"'<' and '>' are allowed."
            )

        if None in (first_row, first_column, second_row, second_column):
            continue
        first_cell = _to_cell(
            first_row, first_column, size, line_number, problems
        )
        second_cell = _to_cell(
            second_row, second_column, size, line_number, problems
        )
        if first_cell is None or second_cell is None:
            continue

        if not _cells_are_adjacent(first_cell, second_cell):
            problems.append(
                f"Line {line_number}: cells {format_cell(first_cell)} and "
                f"{format_cell(second_cell)} are not horizontally or "
                f"vertically adjacent."
            )
            continue

        cell_pair = frozenset((first_cell, second_cell))
        if cell_pair in line_of_pair:
            problems.append(
                f"Line {line_number}: the pair {format_cell(first_cell)} "
                f"and {format_cell(second_cell)} already has a clue "
                f"(line {line_of_pair[cell_pair]})."
            )
            continue
        if not operator_is_valid:
            continue

        line_of_pair[cell_pair] = line_number
        if operator == "<":
            clues.append(InequalityClue(first_cell, second_cell))
        else:
            clues.append(InequalityClue(second_cell, first_cell))
    return clues


def _cells_are_adjacent(first_cell: Cell, second_cell: Cell) -> bool:
    """Return True for horizontal or vertical neighbours (not diagonal)."""
    row_gap = abs(first_cell[0] - second_cell[0])
    column_gap = abs(first_cell[1] - second_cell[1])
    return row_gap + column_gap == 1


# ----------------------------------------------------------------------
# Shared field helpers
# ----------------------------------------------------------------------

def _split_fields(
    text: str,
    expected_count: int,
    expected_layout: str,
    line_number: int,
    problems: list[str],
) -> list[str] | None:
    """Split a comma separated record and check the field count."""
    fields = [part.strip() for part in text.split(",")]
    if len(fields) != expected_count:
        problems.append(
            f"Line {line_number}: '{text}' has {len(fields)} field(s); "
            f"expected {expected_count} in the form {expected_layout}."
        )
        return None
    return fields


def _parse_integer(
    text: str, field_name: str, line_number: int, problems: list[str]
) -> int | None:
    """Return the integer in ``text`` or record a problem and return None."""
    if not INTEGER_PATTERN.fullmatch(text):
        problems.append(
            f"Line {line_number}: {field_name} '{text}' is not a valid "
            f"integer."
        )
        return None
    return int(text)


def _check_in_range(
    number: int, field_name: str, size: int, line_number: int,
    problems: list[str],
) -> bool:
    """Return True when 1 <= number <= size, otherwise record a problem."""
    if 1 <= number <= size:
        return True
    problems.append(
        f"Line {line_number}: {field_name} {number} is out of range. It "
        f"must be between 1 and {size}."
    )
    return False


def _to_cell(
    row: int, column: int, size: int, line_number: int,
    problems: list[str],
) -> Cell | None:
    """Convert one-based row and column to a zero-based cell."""
    row_ok = _check_in_range(row, "row", size, line_number, problems)
    column_ok = _check_in_range(column, "column", size, line_number, problems)
    if not (row_ok and column_ok):
        return None
    return (row - 1, column - 1)
