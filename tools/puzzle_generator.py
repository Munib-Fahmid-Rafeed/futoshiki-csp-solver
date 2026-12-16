"""Regenerate the seeded test puzzles.

Rebuilds the 4x4, 6x6 and 8x8 easy/hard puzzles and unsolvable_6x6.txt.

Usage::

    python -m tools.puzzle_generator
"""
import random
from pathlib import Path

Cell = tuple[int, int]
PUZZLE_DIRECTORY = Path(__file__).resolve().parent.parent / "puzzles"
SOLVABLE_DIRECTORY = PUZZLE_DIRECTORY / "solvable"
UNSOLVABLE_DIRECTORY = PUZZLE_DIRECTORY / "unsolvable"
UNIQUE_SOLUTION_COUNT = 1
SOLUTION_COUNT_LIMIT = 2
COUNTER_NODE_BUDGET = 20_000


class SearchBudgetExceededError(Exception):
    """Raised when the solution counter runs past its node budget.
    """


# -------------------------------------------------------------------
#  Latin Square
# --------------------------------------------------------------------

def generate_latin_square(size: int, rng: random.Random) -> list[list[int]]:
    """Fill an N by N grid row by row with random backtracking.
    """
    grid = [[0] * size for _ in range(size)]

    def fill(position: int) -> bool:
        if position == size * size:
            return True
        row, column = divmod(position, size)
        used = set(grid[row][:column]) | {grid[r][column] for r in range(row)}
        candidates = [v for v in range(1, size + 1) if v not in used]
        rng.shuffle(candidates)
        for value in candidates:
            grid[row][column] = value
            if fill(position + 1):
                return True
        grid[row][column] = 0
        return False

    fill(0)
    return grid


# ----------------------------------------------------------------------
# Independent solution counter
# -------------------------------------------------------------------

def count_solutions(
    size: int,
    givens: dict[Cell, int],
    less_than_pairs: list[tuple[Cell, Cell]],
    limit: int = SOLUTION_COUNT_LIMIT,
) -> int:
    """Count solutions, stopping early once ``limit`` is reached."""
    smaller_partners: dict[Cell, list[Cell]] = {}
    larger_partners: dict[Cell, list[Cell]] = {}
    for smaller, larger in less_than_pairs:
        larger_partners.setdefault(smaller, []).append(larger)
        smaller_partners.setdefault(larger, []).append(smaller)

    cells = [(row, column) for row in range(size)
             for column in range(size)]
    units = ([[(row, column) for column in range(size)]
              for row in range(size)]
             + [[(row, column) for row in range(size)]
                for column in range(size)])
    peers = {
        cell: [other for other in cells if other != cell
               and (other[0] == cell[0] or other[1] == cell[1])]
        for cell in cells
    }

    start_state = {cell: set(range(1, size + 1)) for cell in cells}
    for cell, value in givens.items():
        start_state[cell] = {value}

    def propagate(state) -> bool:
        """Prune to a fixpoint; return False if any domain empties!
        """
        changed = True
        while changed:
            changed = False
            for smaller, larger in less_than_pairs:
                if not state[smaller] or not state[larger]:
                    return False
                lowest = min(state[smaller])
                highest = max(state[larger])
                trimmed_larger = {v for v in state[larger] if v > lowest}
                trimmed_smaller = {v for v in state[smaller] if v < highest}
                if trimmed_larger != state[larger]:
                    state[larger] = trimmed_larger
                    changed = True
                if trimmed_smaller != state[smaller]:
                    state[smaller] = trimmed_smaller
                    changed = True
            # A settled cell removes its value from ALL peers
            for cell in cells:
                if len(state[cell]) == 1:
                    value = next(iter(state[cell]))
                    for peer in peers[cell]:
                        if value in state[peer]:
                            state[peer] = state[peer] - {value}
                            changed = True
                elif not state[cell]:
                    return False
            # A value with only 1 possible home in a unit must go there.
            for unit in units:
                for value in range(1, size + 1):
                    homes = [cell for cell in unit if value in state[cell]]
                    if not homes:
                        return False
                    if len(homes) == 1 and len(state[homes[0]]) > 1:
                        state[homes[0]] = {value}
                        changed = True
        return all(state[cell] for cell in cells)

    found = 0
    nodes_searched = 0

    def search(state) -> None:
        nonlocal found, nodes_searched
        nodes_searched += 1
        if nodes_searched > COUNTER_NODE_BUDGET:
            raise SearchBudgetExceededError
        if not propagate(state):
            return
        open_cells = [cell for cell in cells if len(state[cell]) > 1]
        if not open_cells:
            found += 1
            return
        cell = min(open_cells, key=lambda c: (len(state[c]), c))
        for value in sorted(state[cell]):
            next_state = {c: set(v) for c, v in state.items()}
            next_state[cell] = {value}
            search(next_state)
            if found >= limit:
                return

    try:
        search(start_state)
    except SearchBudgetExceededError:
        return limit
    return found


# --------------------------------------------------------------------
# Clue reduction
# --------------------------------------------------------------------

def all_inequalities_from_solution(
    solution: list[list[int]],
) -> list[tuple[Cell, Cell]]:
    """Return every adjacent pair as (smaller_cell, larger_cell)."""
    size = len(solution)
    pairs = []
    for row in range(size):
        for column in range(size):
            for other in ((row, column + 1), (row + 1, column)):
                if other[0] >= size or other[1] >= size:
                    continue
                here = solution[row][column]
                there = solution[other[0]][other[1]]
                pairs.append(((row, column), other) if here < there
                             else (other, (row, column)))
    return pairs


def make_minimal_puzzle(solution, rng: random.Random):
    """Greedily remove clues while the solution stays unique."""
    size = len(solution)
    givens = {(r, c): solution[r][c] for r in range(size)
              for c in range(size)}
    inequalities = all_inequalities_from_solution(solution)

    # Try removing givens first. Givens carry far more information than
    # inequalities, so this keeps the many inequality clues that make a
    # puzzle look and play like a real Futoshiki.
    given_order = [("given", cell) for cell in givens]
    inequality_order = [("inequality", pair) for pair in inequalities]
    rng.shuffle(given_order)
    rng.shuffle(inequality_order)
    clue_order = given_order + inequality_order

    for clue_kind, clue in clue_order:
        if clue_kind == "given":
            trial_givens = dict(givens)
            del trial_givens[clue]
            if count_solutions(size, trial_givens, inequalities) == 1:
                givens = trial_givens
        else:
            trial_inequalities = [p for p in inequalities if p != clue]
            if count_solutions(size, givens, trial_inequalities) == 1:
                inequalities = trial_inequalities
    return givens, inequalities


def add_back_givens(solution, givens, extra_given_count, rng):
    """Return ``givens`` plus ``extra_given_count`` revealed cells
    """
    size = len(solution)
    hidden = [(r, c) for r in range(size) for c in range(size)
              if (r, c) not in givens]
    rng.shuffle(hidden)
    easier = dict(givens)
    for cell in hidden[:extra_given_count]:
        easier[cell] = solution[cell[0]][cell[1]]
    return easier


def make_unsolvable(size, givens, inequalities, rng):
    """Flip exactly one clue so that the puzzle has no solution."""
    flip_order = list(range(len(inequalities)))
    rng.shuffle(flip_order)
    for index in flip_order:
        smaller, larger = inequalities[index]
        if smaller in givens or larger in givens:
            continue  # Keepn hidden from a quick glance.
        working = list(inequalities)
        working[index] = (larger, smaller)
        if count_solutions(size, givens, working) == 0:
            return working
    raise RuntimeError("Could not produce an unsolvable variant.")


# --------------------------------------------------------------------
# File output
# --------------------------------------------------------------------

def write_puzzle_file(path, size, givens, inequalities, header_lines):
    """Write a puzzle in the one-based puzzle text format."""
    lines = [f"# {text}" for text in header_lines]
    lines += ["SIZE", str(size), "GIVENS"]
    for (row, column), value in sorted(givens.items()):
        lines.append(f"{row + 1},{column + 1},{value}")
    lines.append("INEQUALITIES")
    for (smaller, larger) in sorted(inequalities):
        lines.append(
            f"{smaller[0] + 1},{smaller[1] + 1},<,"
            f"{larger[0] + 1},{larger[1] + 1}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate_puzzle_pair(size: int, seed: int, extra_given_share: float):
    """Write an easy and a hard puzzle sharing one hidden solution.

    Returns the easy givens and the shared inequalities.
    """
    rng = random.Random(seed)
    solution = generate_latin_square(size, rng)
    hard_givens, inequalities = make_minimal_puzzle(solution, rng)
    extra = round(size * size * extra_given_share)
    easy_givens = add_back_givens(solution, hard_givens, extra, rng)

    for difficulty, givens in (("hard", hard_givens), ("easy", easy_givens)):
        path = SOLVABLE_DIRECTORY / f"futoshiki_{size}x{size}_{difficulty}.txt"
        write_puzzle_file(path, size, givens, inequalities, [
            f"{size}x{size} {difficulty}: {len(givens)} givens, "
            f"{len(inequalities)} inequalities, unique solution",
            f"Generated by tools/puzzle_generator.py with seed {seed}",
        ])
        print(f"wrote {path.name}")
    return easy_givens, inequalities


def main() -> None:
    """Regenerate the seeded puzzle set."""
    SOLVABLE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    UNSOLVABLE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    generate_puzzle_pair(size=4, seed=4, extra_given_share=0.25)
    six_easy_givens, six_inequalities = generate_puzzle_pair(
        size=6, seed=6, extra_given_share=0.25
    )
    generate_puzzle_pair(size=8, seed=8, extra_given_share=0.25)

    rng = random.Random(66)
    unsolvable_inequalities = make_unsolvable(
        6, six_easy_givens, six_inequalities, rng
    )
    path = UNSOLVABLE_DIRECTORY / "unsolvable_6x6.txt"
    write_puzzle_file(path, 6, six_easy_givens, unsolvable_inequalities, [
        "6x6 unsolvable: correctly formatted, but no assignment satisfies",
        "every constraint. Made by flipping one clue of the 6x6 easy puzzle.",
    ])
    print(f"wrote {path.name}")


if __name__ == "__main__":
    main()
