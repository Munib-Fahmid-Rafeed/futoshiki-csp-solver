# Futoshiki CSP Solver

A Futoshiki puzzle solver that models the puzzle as a **constraint satisfaction problem (CSP)** and
solves it with two approaches, so they can be compared side by side:

1. **Basic backtracking**: fills cells in row-major order, tries values in ascending order, and backs
   up as soon as a value breaks a rule.
2. **AC-3 enhanced backtracking**: runs **AC-3** arc consistency before the search and again after every
   guess, chooses the next cell with **MRV** (minimum remaining values) and the **degree heuristic** as
   a tie-breaker, and orders values with **LCV** (least constraining value).

It comes with a Tkinter desktop app, a benchmark script, a set of test puzzles from 4×4 to 9×9, an
independent solution validator, and a unit-test suite. Only the Python standard library is used.

![The app solving a 9×9 hard puzzle with the AC-3 solver](docs/images/solved_9x9_ac3.png)

## What is Futoshiki?

Futoshiki is played on an N×N grid:

* every row and every column must contain the numbers 1 to N exactly once,
* some cells start with a fixed (given) number,
* `<` and `>` signs between neighbouring cells must hold.

## How it is modelled as a CSP

| CSP part | In this project |
|---|---|
| Variables | One per cell, N² in total |
| Domains | {1, …, N}; a given cell has only its own value |
| Constraints | All binary: every pair of cells in the same row or column must differ, and each clue is a directed `<` / `>` constraint between two adjacent cells |

Every constraint is stored in both directions as an arc, which is what AC-3's `REVISE(Xi, Xj)` works on.

## Results at a glance

Both solvers were run on every puzzle with a 60-second time-out (Windows 11, Python 3.14.8).
The full output is in [`docs/benchmark_results.txt`](docs/benchmark_results.txt).

![Nodes visited per puzzle, basic vs AC-3](docs/images/chart_nodes.png)

* AC-3 enhanced search visited fewer nodes on **every** puzzle: 5× fewer on the easiest and
  more than 65,000× fewer on the 7×7 hard puzzle.
* It was the only solver to finish the 8×8 and 9×9 hard puzzles; basic backtracking timed out on both.
* On very small puzzles basic backtracking can still be faster in wall-clock time, because each AC-3
  node does far more work (copying domains and propagating).

![Nodes visited on the hard puzzles by grid size](docs/images/chart_hard_scaling.png)

## Requirements

* Python **3.10 or newer**
* No third-party packages. Tkinter ships with the python.org installers for Windows and macOS;
  on Debian/Ubuntu install it with `sudo apt install python3-tk`.

## Getting started

```bash
git clone https://github.com/<your-username>/futoshiki-csp-solver.git
cd futoshiki-csp-solver
python main.py
```

On macOS/Linux you may need `python3` instead of `python`.

| What | Command |
|---|---|
| Open the app | `python main.py` |
| Run both solvers on every puzzle and print a results table | `python run_benchmarks.py` |
| Same, with a different time-out (seconds) | `python run_benchmarks.py --timeout 30` |
| Run only chosen puzzles | `python run_benchmarks.py puzzles/solvable/futoshiki_7x7_hard.txt` |
| Run the unit tests | `python -m unittest discover -s tests -t .` |
| Regenerate the seeded puzzles | `python -m tools.puzzle_generator` |

Run every command from the repository root (the folder that holds `main.py`).

## Using the app

1. Click **Load Puzzle…** and choose a `.txt` file from `puzzles/`.
2. Choose **Basic Backtracking** or **AC-3 Enhanced Backtracking**.
3. Optionally change the time-out (default 60 seconds).
4. Click **Solve**. The status, nodes visited and runtime appear in the sidebar, the solution fills the
   board (solver values in blue, givens in bold on grey), and the run log shows the result of the
   independent check.

| Basic backtracking timing out on a 9×9 hard puzzle | AC-3 proving a 7×7 puzzle has no solution |
|---|---|
| ![Time-out](docs/images/timeout_9x9_basic.png) | ![No solution](docs/images/unsolvable_7x7.png) |

Malformed files are rejected safely: every problem is listed with its line number, and the app keeps
running.

![A malformed file being rejected](docs/images/malformed_file_rejected.png)

## Project structure

```
futoshiki-csp-solver/
├── main.py                  # starts the app
├── run_benchmarks.py        # runs both solvers on every puzzle and prints a table
├── futoshiki/               # core logic (no GUI code)
│   ├── puzzle_model.py      #   puzzle, cell and clue data types
│   ├── puzzle_parser.py     #   reads and validates puzzle files
│   ├── futoshiki_solver.py  #   basic backtracking and AC-3 enhanced search
│   ├── solver_result.py     #   result type shared by the app and the benchmarks
│   └── solution_validator.py#   independent checker for finished grids
├── futoshiki_gui/           # Tkinter app
│   ├── main_window.py       #   window layout and controls
│   ├── board_canvas.py      #   draws the grid and the clue chevrons
│   └── gui_shared.py        #   background solving thread and status text
├── puzzles/
│   ├── solvable/            # sample + easy/hard puzzles from 4×4 to 9×9
│   ├── unsolvable/          # correctly formatted puzzles with no solution
│   └── malformed/           # files that break the format on purpose
├── tests/                   # unit tests (parser, solvers, validator)
├── tools/
│   └── puzzle_generator.py  # rebuilds the seeded test puzzles
└── docs/                    # screenshots, charts and recorded benchmark output
```

## Puzzle file format

```
SIZE
4
GIVENS
1,1,2
2,3,1
INEQUALITIES
1,2,>,1,3
```

* `GIVENS` records are `row,column,value`; `INEQUALITIES` records are `row1,column1,operator,row2,column2`
  with `<` or `>`, between horizontally or vertically adjacent cells.
* Rows and columns are numbered from 1.
* Blank lines and lines starting with `#` are ignored.
* All three headings must appear in this order, even when a section is empty.

## How the solvers are measured

* **Nodes visited**: one node is counted each time a solver tries a value on a cell that is not yet
  assigned (rejected tries included). Given cells are never counted.
* **Runtime**: measured with `time.perf_counter()` from just before the constraint model is built until
  a result is returned. Loading the file and drawing the board are not included.
* **Independent check**: every returned grid is re-checked by `solution_validator.py`, which shares no
  code with the solvers: completeness, value ranges, row and column uniqueness, unchanged givens, and
  every inequality.
