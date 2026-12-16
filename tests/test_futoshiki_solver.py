"""Tests for both solvers, checked by the independent validator."""

import unittest
from collections import deque
from pathlib import Path

from futoshiki.futoshiki_solver import FutoshikiSolver
from futoshiki.puzzle_model import FutoshikiPuzzle, InequalityClue
from futoshiki.puzzle_parser import parse_puzzle_file
from futoshiki.solution_validator import validate_solution
from futoshiki.solver_result import SolverStatus

PUZZLE_DIRECTORY = Path(__file__).resolve().parent.parent / "puzzles"

# Puzzles the basic solver finishes well inside the default time-out.
BASIC_SOLVABLE_FILES = (
    "sample_4x4.txt",
    "futoshiki_4x4_easy.txt",
    "futoshiki_4x4_hard.txt",
    "futoshiki_6x6_easy.txt",
    "futoshiki_6x6_hard.txt",
    "futoshiki_8x8_easy.txt",
)
ALL_SOLVABLE_FILES = BASIC_SOLVABLE_FILES + ("futoshiki_8x8_hard.txt",)
UNSOLVABLE_FILE = "unsolvable_6x6.txt"
SLOW_FOR_BASIC_FILE = "futoshiki_8x8_hard.txt"


def load(file_name: str) -> FutoshikiPuzzle:
    """Find a puzzle file in any puzzles/ subfolder and parse it."""
    return parse_puzzle_file(next(PUZZLE_DIRECTORY.rglob(file_name)))


class SolverCorrectnessTests(unittest.TestCase):

    def assert_solved_and_valid(self, puzzle, result) -> None:
        self.assertIs(result.status, SolverStatus.SOLVED)
        report = validate_solution(puzzle, result.solution_grid)
        self.assertTrue(report.is_valid, report.problems)
        self.assertGreater(result.runtime_seconds, 0)

    def test_basic_solver_solves_and_validates(self):
        for file_name in BASIC_SOLVABLE_FILES:
            with self.subTest(file_name=file_name):
                puzzle = load(file_name)
                result = FutoshikiSolver(puzzle).solve_with_backtracking()
                self.assert_solved_and_valid(puzzle, result)

    def test_ac3_solver_solves_and_validates(self):
        for file_name in ALL_SOLVABLE_FILES:
            with self.subTest(file_name=file_name):
                puzzle = load(file_name)
                result = FutoshikiSolver(puzzle).solve_with_ac3()
                self.assert_solved_and_valid(puzzle, result)

    def test_unique_puzzles_give_the_same_answer_from_both_solvers(self):
        for file_name in BASIC_SOLVABLE_FILES[1:]:  # Generated = unique.
            with self.subTest(file_name=file_name):
                solver = FutoshikiSolver(load(file_name))
                basic = solver.solve_with_backtracking()
                enhanced = solver.solve_with_ac3()
                self.assertEqual(basic.solution_grid, enhanced.solution_grid)

    def test_unsolvable_puzzle_reports_no_solution(self):
        solver = FutoshikiSolver(load(UNSOLVABLE_FILE))
        for result in (solver.solve_with_backtracking(),
                       solver.solve_with_ac3()):
            with self.subTest(solver=result.solver_name):
                self.assertIs(result.status, SolverStatus.NO_SOLUTION)
                self.assertIsNone(result.solution_grid)

    def test_conflicting_givens_report_no_solution(self):
        puzzle = FutoshikiPuzzle(
            size=2, givens={(0, 0): 2, (0, 1): 1},
            inequalities=(InequalityClue((0, 0), (0, 1)),),
        )
        solver = FutoshikiSolver(puzzle)
        self.assertIs(solver.solve_with_backtracking().status,
                      SolverStatus.NO_SOLUTION)
        self.assertIs(solver.solve_with_ac3().status,
                      SolverStatus.NO_SOLUTION)


class SolverMetricTests(unittest.TestCase):

    def test_time_out_is_reported_with_metrics(self):
        solver = FutoshikiSolver(load(SLOW_FOR_BASIC_FILE),
                                 timeout_seconds=0.05)
        result = solver.solve_with_backtracking()
        self.assertIs(result.status, SolverStatus.TIMED_OUT)
        self.assertGreater(result.nodes_visited, 0)
        self.assertGreaterEqual(result.runtime_seconds, 0.05)

    def test_timeout_must_be_positive(self):
        with self.assertRaises(ValueError):
            FutoshikiSolver(load(UNSOLVABLE_FILE), timeout_seconds=0)

    def test_fully_given_puzzle_visits_no_nodes(self):
        puzzle = FutoshikiPuzzle(
            size=2, givens={(0, 0): 1, (0, 1): 2, (1, 0): 2, (1, 1): 1}
        )
        solver = FutoshikiSolver(puzzle)
        self.assertEqual(solver.solve_with_backtracking().nodes_visited, 0)
        self.assertEqual(solver.solve_with_ac3().nodes_visited, 0)

    def test_counters_reset_between_runs(self):
        solver = FutoshikiSolver(load("futoshiki_4x4_hard.txt"))
        first = solver.solve_with_backtracking()
        second = solver.solve_with_backtracking()
        self.assertEqual(first.nodes_visited, second.nodes_visited)


class Ac3InternalsTests(unittest.TestCase):
    """Direct checks of REVISE and AC-3 on a tiny 2x2 puzzle."""

    def setUp(self):
        # X(1,1) < X(1,2) on a 2x2 grid.
        puzzle = FutoshikiPuzzle(
            size=2, inequalities=(InequalityClue((0, 0), (0, 1)),)
        )
        self.solver = FutoshikiSolver(puzzle)
        self.solver._begin_attempt()  # Sets the time-out deadline.
        self.solver._build_constraint_model()

    def test_revise_removes_unsupported_value(self):
        domains = self.solver._create_initial_domains()
        changed = self.solver._revise(domains, (0, 0), (0, 1))
        self.assertTrue(changed)
        self.assertEqual(domains[(0, 0)], {1})  # 2 has no larger partner.

    def test_revise_reports_no_change_when_supported(self):
        domains = self.solver._create_initial_domains()
        changed = self.solver._revise(domains, (1, 0), (1, 1))
        self.assertFalse(changed)

    def test_ac3_propagates_to_whole_grid(self):
        domains = self.solver._create_initial_domains()
        consistent = self.solver._run_ac3(
            domains, deque(self.solver._all_arcs())
        )
        self.assertTrue(consistent)
        self.assertEqual(
            domains, {(0, 0): {1}, (0, 1): {2}, (1, 0): {2}, (1, 1): {1}}
        )

    def test_copy_domains_is_independent(self):
        domains = self.solver._create_initial_domains()
        copied = self.solver._copy_domains(domains)
        copied[(0, 0)].discard(1)
        self.assertEqual(domains[(0, 0)], {1, 2})


if __name__ == "__main__":
    unittest.main()
