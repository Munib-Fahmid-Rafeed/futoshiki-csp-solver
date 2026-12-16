"""Tests for loading and rejecting puzzle files."""

import unittest

from futoshiki.puzzle_model import InequalityClue
from futoshiki.puzzle_parser import PuzzleFormatError, parse_puzzle_text

SAMPLE_PUZZLE_TEXT = """
SIZE
4
GIVENS
1,1,2
2,3,1
INEQUALITIES
1,2,>,1,3
2,4,>,3,4
3,4,>,4,4
"""


class ValidPuzzleTests(unittest.TestCase):
    """Well formed text should load into the expected model."""

    def test_sample_puzzle_loads_with_zero_based_cells(self):
        puzzle = parse_puzzle_text(SAMPLE_PUZZLE_TEXT)
        self.assertEqual(puzzle.size, 4)
        self.assertEqual(puzzle.givens, {(0, 0): 2, (1, 2): 1})

    def test_greater_than_clues_are_normalised_to_less_than(self):
        puzzle = parse_puzzle_text(SAMPLE_PUZZLE_TEXT)
        # File line "1,2,>,1,3" means X(1,3) < X(1,2).
        self.assertIn(InequalityClue((0, 2), (0, 1)), puzzle.inequalities)

    def test_comments_blank_lines_and_empty_sections_are_allowed(self):
        text = "# note\n\nSIZE\n3\nGIVENS\n\nINEQUALITIES\n# none\n"
        puzzle = parse_puzzle_text(text)
        self.assertEqual(puzzle.givens, {})
        self.assertEqual(puzzle.inequalities, ())


class MalformedPuzzleTests(unittest.TestCase):
    """Every rejection rule raises PuzzleFormatError."""

    def assert_rejected(self, text: str, expected_fragment: str) -> None:
        with self.assertRaises(PuzzleFormatError) as context:
            parse_puzzle_text(text)
        all_problems = "\n".join(context.exception.problems)
        self.assertIn(expected_fragment, all_problems)

    def test_missing_heading(self):
        self.assert_rejected("SIZE\n4\nGIVENS\n", "INEQUALITIES")

    def test_headings_out_of_order(self):
        self.assert_rejected(
            "GIVENS\nSIZE\n4\nINEQUALITIES\n", "expected 'SIZE'"
        )

    def test_repeated_heading(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\nGIVENS\nINEQUALITIES\n", "more than once"
        )

    def test_data_before_heading(self):
        self.assert_rejected(
            "4\nSIZE\n4\nGIVENS\nINEQUALITIES\n", "before any section"
        )

    def test_invalid_integer(self):
        self.assert_rejected(
            "SIZE\nfour\nGIVENS\nINEQUALITIES\n", "not a valid integer"
        )

    def test_python_only_integer_forms_are_rejected(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\n1,1,+2\nINEQUALITIES\n", "not a valid integer"
        )

    def test_size_out_of_range(self):
        self.assert_rejected("SIZE\n1\nGIVENS\nINEQUALITIES\n", "out of range")

    def test_given_value_out_of_range(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\n1,1,5\nINEQUALITIES\n", "out of range"
        )

    def test_wrong_field_count(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\n1,1\nINEQUALITIES\n", "expected 3"
        )

    def test_repeated_cell(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\n1,1,2\n1,1,3\nINEQUALITIES\n",
            "given more than once",
        )

    def test_duplicate_value_in_row(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\n1,1,2\n1,4,2\nINEQUALITIES\n", "same row"
        )

    def test_duplicate_value_in_column(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\n1,1,2\n3,1,2\nINEQUALITIES\n", "same column"
        )

    def test_invalid_operator(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\nINEQUALITIES\n1,1,=,1,2\n", "invalid operator"
        )

    def test_diagonal_cells_are_not_adjacent(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\nINEQUALITIES\n1,1,<,2,2\n", "not horizontally"
        )

    def test_same_cell_is_not_adjacent(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\nINEQUALITIES\n1,1,<,1,1\n", "not horizontally"
        )

    def test_repeated_clue_pair(self):
        self.assert_rejected(
            "SIZE\n4\nGIVENS\nINEQUALITIES\n1,1,<,1,2\n1,2,<,1,1\n",
            "already has a clue",
        )

    def test_every_problem_is_reported_together(self):
        text = "SIZE\n4\nGIVENS\n1,1,x\n9,1,1\nINEQUALITIES\n1,1,?,1,2\n"
        with self.assertRaises(PuzzleFormatError) as context:
            parse_puzzle_text(text)
        self.assertEqual(len(context.exception.problems), 3)


if __name__ == "__main__":
    unittest.main()
