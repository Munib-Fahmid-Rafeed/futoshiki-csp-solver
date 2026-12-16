"""GUI helpers that do not depend on any widgets.

Kept apart from the window so the threading, status words and message
text can be read (and tested) without opening a window.

Threading
---------
A solve can run for the whole time-out (60 s by default). Running it on
the GUI thread would freeze the window, so ``BackgroundSolve`` runs it on
a worker thread. Tkinter is not thread safe, so the worker never touches
a widget: it only puts its outcome into a ``queue.Queue``. The window's
own thread calls ``poll()`` from ``after()`` and updates the widgets.

Timing
------
The runtime shown comes from inside the solver (``time.perf_counter``
around initialisation and search), so file selection, thread start-up
and drawing are never included.
"""

import queue
import threading
from pathlib import Path

from futoshiki.futoshiki_solver import (
    AC3_SOLVER_NAME,
    DEFAULT_TIMEOUT_SECONDS,
    FutoshikiSolver,
)
from futoshiki.puzzle_model import FutoshikiPuzzle
from futoshiki.solution_validator import validate_solution
from futoshiki.solver_result import SolverResult, SolverStatus

WINDOW_TITLE = "Futoshiki CSP Solver"
RESULT_POLL_INTERVAL_MS = 50
MAX_ERRORS_IN_DIALOG = 12
PUZZLE_DIRECTORY = Path(__file__).resolve().parent.parent / "puzzles"
REJECTED_FILE_MESSAGE = (
    "This file was rejected.\nFix the problems listed and load it again."
)

SOLVING_STATUS_TEXT = "Solving..."
READY_STATUS_TEXT = "Ready"
NO_PUZZLE_STATUS_TEXT = "No puzzle loaded"

# Status label colour for each status word.
STATUS_COLOURS = {
    READY_STATUS_TEXT: "#3d3a35",
    NO_PUZZLE_STATUS_TEXT: "#7a756b",
    SOLVING_STATUS_TEXT: "#9a6700",
    SolverStatus.SOLVED.value: "#1a7f37",
    SolverStatus.NO_SOLUTION.value: "#b3261e",
    SolverStatus.INVALID_PUZZLE.value: "#b3261e",
    SolverStatus.TIMED_OUT.value: "#bc4c00",
}


class BackgroundSolve:
    """Runs one solver attempt on a worker thread.

    Usage from a window::

        self.background_solve = BackgroundSolve(puzzle, name, timeout)
        self.after(RESULT_POLL_INTERVAL_MS, self._check_for_result)

        # in _check_for_result:
        outcome = self.background_solve.poll()
        # None -> still running, SolverResult -> done, Exception -> bug
    """

    def __init__(
        self, puzzle: FutoshikiPuzzle, solver_name: str,
        timeout_seconds: float,
    ) -> None:
        self._outcome_queue: queue.Queue = queue.Queue()
        worker = threading.Thread(
            target=self._run,
            args=(puzzle, solver_name, timeout_seconds),
            daemon=True,  # Never keep the program alive after closing.
        )
        worker.start()

    def _run(
        self, puzzle: FutoshikiPuzzle, solver_name: str,
        timeout_seconds: float,
    ) -> None:
        """Worker thread body. Touches no widgets: it only fills the queue."""
        try:
            solver = FutoshikiSolver(puzzle, timeout_seconds=timeout_seconds)
            if solver_name == AC3_SOLVER_NAME:
                result = solver.solve_with_ac3()
            else:
                result = solver.solve_with_backtracking()
            self._outcome_queue.put(result)
        except Exception as error:  # noqa: BLE001
            # Any unexpected bug is handed to the GUI thread and shown in
            # a dialog, instead of silently killing this thread and
            # leaving the window stuck on "Solving...".
            self._outcome_queue.put(error)

    def poll(self) -> SolverResult | Exception | None:
        """Return the outcome once ready, or None while still running."""
        try:
            return self._outcome_queue.get_nowait()
        except queue.Empty:
            return None


def independent_check_text(
    puzzle: FutoshikiPuzzle, result: SolverResult
) -> str:
    """Run the independent validator on a solved grid; return its verdict."""
    report = validate_solution(puzzle, result.solution_grid)
    if report.is_valid:
        return "VALID"
    return "INVALID: " + "; ".join(report.problems)


def format_errors_for_dialog(file_name: str, problems: list[str]) -> str:
    """Return the text for the 'could not be loaded' dialog."""
    shown = problems[:MAX_ERRORS_IN_DIALOG]
    hidden_count = len(problems) - len(shown)
    message = "\n".join(f"• {problem}" for problem in shown)
    if hidden_count:
        message += f"\n...and {hidden_count} more (see the run log)."
    return f"'{file_name}' could not be loaded:\n\n{message}"


def parse_timeout_text(text: str) -> float | None:
    """Return the time-out as a positive number, or None if invalid."""
    try:
        timeout_seconds = float(text.strip())
    except ValueError:
        return None
    return timeout_seconds if timeout_seconds > 0 else None


def invalid_timeout_message(text: str) -> str:
    """Return the error shown when the time-out box is not valid."""
    return (
        f"'{text}' is not a valid time-out. Enter a number of seconds "
        f"greater than zero, for example {DEFAULT_TIMEOUT_SECONDS:g}."
    )
