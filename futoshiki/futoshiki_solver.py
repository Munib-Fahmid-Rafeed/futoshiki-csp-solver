"""The two Futoshiki solvers: basic backtracking and AC-3 enhanced search.

CSP model
---------
* Variables: one per cell.
* Domains: {1..N}; a given cell has only its own value.
* Constraints: every pair of cells sharing a row or a column must be different
  (the all-different rule as != constraints), plus one directed constraint
  per inequality clue.

Measurements (identical for both solvers)
-----------------------------------------
* One node is counted every time the solver tries a value on a variable
  that is not yet assigned.
* Runtime is measured with ``time.perf_counter()`` from immediately before
  the constraint model is built until a result is returned. The
  constructor does no work, so creating a solver is never timed twice.
"""

from collections import deque
from time import perf_counter

from futoshiki.puzzle_model import Cell, FutoshikiPuzzle, Grid
from futoshiki.solver_result import SolverResult, SolverStatus

DEFAULT_TIMEOUT_SECONDS = 60.0
BASIC_SOLVER_NAME = "Basic Backtracking"
AC3_SOLVER_NAME = "AC-3 Enhanced Backtracking"

LESS_THAN = "<"
GREATER_THAN = ">"

Domains = dict[Cell, set[int]]
Arc = tuple[Cell, Cell]


class SolverTimeoutError(Exception):
    """Raised inside a search when the time budget runs out. """


class FutoshikiSolver:
    """Solves one puzzle with either algorithm and records metrics.
    """

    def __init__(
        self,
        puzzle: FutoshikiPuzzle,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        self.puzzle = puzzle
        self.timeout_seconds = timeout_seconds
        self.nodes_visited = 0
        self._deadline = 0.0
        self._all_cells: list[Cell] = []
        self._neighbours: dict[Cell, tuple[Cell, ...]] = {}
        self._inequality_relations: dict[Arc, str] = {}

    # ------------------------------------------------------------------
    # Public solver entry points
    # ----------------------------------------------------------------

    def solve_with_backtracking(self) -> SolverResult:
        """Baseline solver: row-major order, ascending values, no pruning.

        Uses none of AC-3, forward checking, MRV, MCV or LCV. A value is
        only checked against occupied cells.
        """
        start_time = self._begin_attempt()
        self._build_constraint_model()
        assignment: dict[Cell, int] = dict(self.puzzle.givens)
        unfilled_cells = [
            cell for cell in self._all_cells if cell not in assignment
        ]

        try:
            if not self._givens_are_mutually_consistent():
                status = SolverStatus.NO_SOLUTION
            elif self._backtrack_in_row_major_order(
                assignment, unfilled_cells, 0
            ):
                status = SolverStatus.SOLVED
            else:
                status = SolverStatus.NO_SOLUTION
        except SolverTimeoutError:
            status = SolverStatus.TIMED_OUT

        grid = (
            self._assignment_to_grid(assignment)
            if status is SolverStatus.SOLVED else None
        )
        return self._finish_attempt(BASIC_SOLVER_NAME, status, grid,
                                    start_time)

    def solve_with_ac3(self) -> SolverResult:
        """Enhanced solver: AC-3 propagation inside backtracking search.

        Variable choice uses MRV, ties broken by the most constraining
        variable. Values are tried in least constraining value order.
        """
        start_time = self._begin_attempt()
        self._build_constraint_model()
        domains = self._create_initial_domains()
        assigned_cells = set(self.puzzle.givens)
        solved_domains: Domains | None = None

        try:
            if self._run_ac3(domains, deque(self._all_arcs())):
                solved_domains = self._backtrack_with_propagation(
                    domains, assigned_cells
                )
            status = (
                SolverStatus.SOLVED if solved_domains is not None
                else SolverStatus.NO_SOLUTION
            )
        except SolverTimeoutError:
            status = SolverStatus.TIMED_OUT

        grid = (
            self._domains_to_grid(solved_domains)
            if solved_domains is not None else None
        )
        return self._finish_attempt(AC3_SOLVER_NAME, status, grid, start_time)

    # -----------------------------------------------------------------
    # Basic backtracking internals
    # ------------------------------------------------------------------

    def _backtrack_in_row_major_order(
        self,
        assignment: dict[Cell, int],
        unfilled_cells: list[Cell],
        position: int,
    ) -> bool:
        """Fill ``unfilled_cells[position:]``; return True on success.

        ``assignment`` is changed in place: a value is added before the
        recursive call and deleted again if that branch fails.
        """
        if position == len(unfilled_cells):
            return True

        cell = unfilled_cells[position]
        for value in self.puzzle.value_range():
            self._record_node_attempt()
            if not self._is_consistent_with_assignment(
                cell, value, assignment
            ):
                continue  # Backtrack immediately on any violation.
            assignment[cell] = value
            if self._backtrack_in_row_major_order(
                assignment, unfilled_cells, position + 1
            ):
                return True
            del assignment[cell]
        return False

    def _is_consistent_with_assignment(
        self, cell: Cell, value: int, assignment: dict[Cell, int]
    ) -> bool:
        """Check ``value`` against every neighbour that already has one.

        Givens live in ``assignment`` from the start, so fixed values are
        checked here too. Neighbours still empty are skipped because their
        constraints cannot be judged yet.
        """
        for neighbour in self._neighbours[cell]:
            neighbour_value = assignment.get(neighbour)
            if neighbour_value is None:
                continue
            if not self._values_are_compatible(
                cell, value, neighbour, neighbour_value
            ):
                return False
        return True

    def _givens_are_mutually_consistent(self) -> bool:
        """Return False if two givens already break a constraint."""
        givens = self.puzzle.givens
        for cell, value in givens.items():
            for neighbour in self._neighbours[cell]:
                if neighbour in givens and not self._values_are_compatible(
                    cell, value, neighbour, givens[neighbour]
                ):
                    return False
        return True

    # ------------------------------------------------------------------
    # AC-3 enhanced internals
    # ------------------------------------------------------------------

    def _backtrack_with_propagation(
        self, domains: Domains, assigned_cells: set[Cell]
    ) -> Domains | None:
        """Search with AC-3 after every tentative assignment.

        Domain state handling (copy-on-assign):
            Before each value is tried, every domain is copied with
            ``_copy_domains`` (a new set for every cell). The copy's domain
            for ``cell`` is set to {value}, and AC-3 runs on the copy only,
            starting from the arcs (neighbour, cell). If AC-3 empties a
            domain, or the deeper search fails, the copy is simply
            discarded. The caller's ``domains`` are never modified, so they
            are automatically restored for the next value; no undo step is
            needed.

        Returns:
            Fully reduced domains (one value per cell), or None.
        """
        if len(assigned_cells) == len(self._all_cells):
            return domains

        cell = self._select_unassigned_variable(domains, assigned_cells)
        ordered_values = self._order_values_least_constraining(
            cell, domains, assigned_cells
        )

        for value in ordered_values:
            self._record_node_attempt()
            trial_domains = self._copy_domains(domains)
            trial_domains[cell] = {value}
            affected_arcs = deque(
                (neighbour, cell) for neighbour in self._neighbours[cell]
            )
            if not self._run_ac3(trial_domains, affected_arcs):
                continue  # A domain emptied: this value fails.

            assigned_cells.add(cell)
            result = self._backtrack_with_propagation(
                trial_domains, assigned_cells
            )
            if result is not None:
                return result
            assigned_cells.remove(cell)
        return None

    def _run_ac3(self, domains: Domains, arc_queue: deque[Arc]) -> bool:
        """Make every queued arc consistent, propagating changes.

        Modifies ``domains`` in place. Returns False as soon as any domain
        becomes empty, which means the current branch cannot succeed.
        """
        arcs_in_queue = set(arc_queue)
        while arc_queue:
            self._check_time_remaining()
            tail_cell, head_cell = arc_queue.popleft()
            arcs_in_queue.discard((tail_cell, head_cell))

            if not self._revise(domains, tail_cell, head_cell):
                continue
            if not domains[tail_cell]:
                return False

            # tail_cell lost values, so every arc pointing at it must be
            # rechecked, except the one from head_cell we just used.
            for neighbour in self._neighbours[tail_cell]:
                arc = (neighbour, tail_cell)
                if neighbour != head_cell and arc not in arcs_in_queue:
                    arc_queue.append(arc)
                    arcs_in_queue.add(arc)
        return True

    def _revise(
        self, domains: Domains, tail_cell: Cell, head_cell: Cell
    ) -> bool:
        """REVISE(Xi, Xj): drop each x in Di with no supporting y in Dj.

        Returns True when Di (the tail's domain) was reduced.
        """
        head_domain = domains[head_cell]
        unsupported_values = {
            tail_value
            for tail_value in domains[tail_cell]
            if not any(
                self._values_are_compatible(
                    tail_cell, tail_value, head_cell, head_value
                )
                for head_value in head_domain
            )
        }
        if not unsupported_values:
            return False
        domains[tail_cell] -= unsupported_values
        return True

    def _select_unassigned_variable(
        self, domains: Domains, assigned_cells: set[Cell]
    ) -> Cell:
        """MRV first; break ties with the most constraining variable.
        """
        unassigned_cells = [
            cell for cell in self._all_cells if cell not in assigned_cells
        ]
        return min(
            unassigned_cells,
            key=lambda cell: (
                len(domains[cell]),
                -self._count_unassigned_neighbours(cell, assigned_cells),
            ),
        )

    def _order_values_least_constraining(
        self, cell: Cell, domains: Domains, assigned_cells: set[Cell]
    ) -> list[int]:
        """LCV: try first the values that rule out the fewest options.

        """
        unassigned_neighbours = [
            neighbour for neighbour in self._neighbours[cell]
            if neighbour not in assigned_cells
        ]

        def values_ruled_out(value: int) -> int:
            return sum(
                1
                for neighbour in unassigned_neighbours
                for neighbour_value in domains[neighbour]
                if not self._values_are_compatible(
                    cell, value, neighbour, neighbour_value
                )
            )

        return sorted(
            domains[cell], key=lambda value: (values_ruled_out(value), value)
        )

    def _create_initial_domains(self) -> Domains:
        """Return {1..N} for open cells and {v} for given cells."""
        full_domain = set(self.puzzle.value_range())
        return {
            cell: (
                {self.puzzle.givens[cell]}
                if cell in self.puzzle.givens else set(full_domain)
            )
            for cell in self._all_cells
        }

    def _all_arcs(self) -> list[Arc]:
        """Return both directions of every binary constraint."""
        return [
            (cell, neighbour)
            for cell in self._all_cells
            for neighbour in self._neighbours[cell]
        ]

    def _count_unassigned_neighbours(
        self, cell: Cell, assigned_cells: set[Cell]
    ) -> int:
        """Return how many constraint partners are still unassigned."""
        return sum(
            1 for neighbour in self._neighbours[cell]
            if neighbour not in assigned_cells
        )

    @staticmethod
    def _copy_domains(domains: Domains) -> Domains:
        """Return an independent copy (a new set for every cell)."""
        return {cell: set(values) for cell, values in domains.items()}

    # ------------------------------------------------------------------
    # Shared constraint model
    # ------------------------------------------------------------------

    def _build_constraint_model(self) -> None:
        """Precompute neighbours and directed inequality relations."""
        size = self.puzzle.size
        self._all_cells = self.puzzle.all_cells()
        self._neighbours = {}
        for row, column in self._all_cells:
            row_peers = [(row, other) for other in range(size)
                         if other != column]
            column_peers = [(other, column) for other in range(size)
                            if other != row]
            self._neighbours[(row, column)] = tuple(row_peers + column_peers)

        # Store each clue in both directions so a lookup works whichever
        # cell is the arc's tail.
        self._inequality_relations = {}
        for clue in self.puzzle.inequalities:
            smaller, larger = clue.smaller_cell, clue.larger_cell
            self._inequality_relations[(smaller, larger)] = LESS_THAN
            self._inequality_relations[(larger, smaller)] = GREATER_THAN

    def _values_are_compatible(
        self, first_cell: Cell, first_value: int,
        second_cell: Cell, second_value: int,
    ) -> bool:
        """Test every binary constraint between two neighbouring cells."""
        if first_value == second_value:
            return False  # Neighbours share a row or column.
        relation = self._inequality_relations.get((first_cell, second_cell))
        if relation == LESS_THAN:
            return first_value < second_value
        if relation == GREATER_THAN:
            return first_value > second_value
        return True

    # ------------------------------------------------------------------
    # Metrics, timeout and result helpers
    # ------------------------------------------------------------------

    def _begin_attempt(self) -> float:
        """Reset counters, start the clock, and return the start time."""
        start_time = perf_counter()
        self.nodes_visited = 0
        self._deadline = start_time + self.timeout_seconds
        return start_time

    def _record_node_attempt(self) -> None:
        """Count one node, then stop the search if time is up."""
        self.nodes_visited += 1
        self._check_time_remaining()

    def _check_time_remaining(self) -> None:
        """Raise SolverTimeoutError once the deadline has passed."""
        if perf_counter() >= self._deadline:
            raise SolverTimeoutError

    def _finish_attempt(
        self, solver_name: str, status: SolverStatus,
        grid: Grid | None, start_time: float,
    ) -> SolverResult:
        """Stop the clock and package the measurements."""
        runtime_seconds = perf_counter() - start_time
        return SolverResult(
            solver_name=solver_name,
            status=status,
            solution_grid=grid,
            nodes_visited=self.nodes_visited,
            runtime_seconds=runtime_seconds,
        )

    def _assignment_to_grid(self, assignment: dict[Cell, int]) -> Grid:
        """Turn a complete assignment into ``grid[row][column]``."""
        size = self.puzzle.size
        return [[assignment[(row, column)] for column in range(size)]
                for row in range(size)]

    def _domains_to_grid(self, domains: Domains) -> Grid:
        """Turn fully reduced domains into grid."""
        return self._assignment_to_grid(
            {cell: next(iter(values)) for cell, values in domains.items()}
        )
