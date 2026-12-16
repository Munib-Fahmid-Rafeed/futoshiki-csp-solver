"""Run both solvers on every puzzle file and print a comparison table.

For each file this script:
  * loads it with the same parser the GUI uses (malformed files are
    reported as rejected, never crash the run),
  * runs Basic Backtracking and AC-3 Enhanced Backtracking,
  * prints nodes visited and runtime for every attempt,
  * re-checks every returned grid with the independent validator.

Usage::

    python run_benchmarks.py                    # every file under puzzles/
    python run_benchmarks.py --timeout 10       # shorter time-out
    python run_benchmarks.py puzzles/solvable/a.txt ...  # chosen files only
"""

import argparse
import platform
from pathlib import Path

from futoshiki.futoshiki_solver import DEFAULT_TIMEOUT_SECONDS, FutoshikiSolver
from futoshiki.puzzle_parser import PuzzleFormatError, parse_puzzle_file
from futoshiki.solution_validator import validate_solution
from futoshiki.solver_result import SolverResult, SolverStatus

PUZZLE_DIRECTORY = Path(__file__).resolve().parent / "puzzles"
TABLE_ROW_FORMAT = "{:<32} {:<28} {:<12} {:>14} {:>12}  {}"


def build_argument_parser() -> argparse.ArgumentParser:
    """Describe the command line options."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "puzzle_files", nargs="*", type=Path,
        help="Puzzle files to run (default: every .txt under puzzles/).",
    )
    parser.add_argument(
        "--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Seconds per solver attempt (default "
             f"{DEFAULT_TIMEOUT_SECONDS:g}).",
    )
    return parser


def describe_verification(puzzle, result: SolverResult) -> str:
    """Return the independent validator's verdict for one result."""
    if result.status is not SolverStatus.SOLVED:
        return "n/a (no grid returned)"
    report = validate_solution(puzzle, result.solution_grid)
    if report.is_valid:
        return "VALID"
    return "INVALID: " + "; ".join(report.problems)


def run_one_file(puzzle_path: Path, timeout_seconds: float) -> None:
    """Load one file, run both solvers, and print one row per solver."""
    try:
        puzzle = parse_puzzle_file(puzzle_path)
    except PuzzleFormatError as error:
        print(TABLE_ROW_FORMAT.format(
            puzzle_path.name, "(parser)", "Invalid", "-", "-",
            f"rejected safely: {len(error.problems)} problem(s)",
        ))
        for problem in error.problems:
            print(f"{'':<34}- {problem}")
        return

    solver = FutoshikiSolver(puzzle, timeout_seconds=timeout_seconds)
    for result in (solver.solve_with_backtracking(), solver.solve_with_ac3()):
        print(TABLE_ROW_FORMAT.format(
            puzzle_path.name,
            result.solver_name,
            result.status.value,
            f"{result.nodes_visited:,}",
            f"{result.runtime_seconds:.6f}",
            describe_verification(puzzle, result),
        ))


def main() -> None:
    """Entry point."""
    arguments = build_argument_parser().parse_args()
    puzzle_paths = arguments.puzzle_files or sorted(
        PUZZLE_DIRECTORY.rglob("*.txt")
    )

    print(f"Machine: {platform.platform()} | Python "
          f"{platform.python_version()} | time-out {arguments.timeout:g} s")
    print(TABLE_ROW_FORMAT.format(
        "Puzzle", "Solver", "Status", "Nodes visited", "Runtime (s)",
        "Independent check",
    ))
    print("-" * 125)
    for puzzle_path in puzzle_paths:
        run_one_file(puzzle_path, arguments.timeout)


if __name__ == "__main__":
    main()
