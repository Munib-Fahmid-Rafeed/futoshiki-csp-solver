"""The value every solver returns, shared by the GUI and the benchmarks."""

from dataclasses import dataclass
from enum import Enum

from futoshiki.puzzle_model import Grid


class SolverStatus(Enum):
    """Final state of one solve attempt. Values are the GUI labels.
    """

    SOLVED = "Solved"
    NO_SOLUTION = "No solution"
    TIMED_OUT = "Time out"
    INVALID_PUZZLE = "Invalid puzzle"


@dataclass
class SolverResult:
    """Everything measured during one solve attempt.

    Attributes:
        solver_name: Which algorithm produced this result.
        status: How it ended.
        solution_grid: The filled grid when status is solved.
        nodes_visited: Value attempted on unassigned variables.
        runtime_seconds: Wall-clock time from time.perf_counter().
    """

    solver_name: str
    status: SolverStatus
    solution_grid: Grid | None
    nodes_visited: int
    runtime_seconds: float

    def summary_line(self) -> str:
        """Return a one line report for the console and the GUI."""
        return (
            f"{self.solver_name}: {self.status.value} | "
            f"nodes visited: {self.nodes_visited:,} | "
            f"runtime: {self.runtime_seconds:.6f} s"
        )
