"""Main application window, built with Tkinter and ttk only.

Layout:

* a sidebar with Load, the solver choice, the time-out box, Solve,
  the status, the metrics and a legend,
* the ``PuzzleBoardCanvas`` on the right,
* a run log underneath,
* solving on a worker thread through ``BackgroundSolve``.
"""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from futoshiki.futoshiki_solver import (
    AC3_SOLVER_NAME,
    BASIC_SOLVER_NAME,
    DEFAULT_TIMEOUT_SECONDS,
)
from futoshiki.puzzle_model import FutoshikiPuzzle
from futoshiki.puzzle_parser import PuzzleFormatError, parse_puzzle_file
from futoshiki.solver_result import SolverResult, SolverStatus
from futoshiki_gui.board_canvas import LIGHT_PALETTE, PuzzleBoardCanvas
from futoshiki_gui.gui_shared import (
    NO_PUZZLE_STATUS_TEXT,
    PUZZLE_DIRECTORY,
    READY_STATUS_TEXT,
    REJECTED_FILE_MESSAGE,
    RESULT_POLL_INTERVAL_MS,
    SOLVING_STATUS_TEXT,
    STATUS_COLOURS,
    WINDOW_TITLE,
    BackgroundSolve,
    format_errors_for_dialog,
    independent_check_text,
    invalid_timeout_message,
    parse_timeout_text,
)

INITIAL_WINDOW_SIZE = "1060x720"
MINIMUM_WINDOW_SIZE = (860, 600)
SIDEBAR_WIDTH = 280
SIDEBAR_PADDING = 20
TTK_THEME = "clam"  # Available on Windows, macOS and Linux.

SIDEBAR_COLOUR = "#e8e5de"
WINDOW_COLOUR = "#f4f1ea"
TEXT_COLOUR = "#1c1b19"
QUIET_TEXT_COLOUR = "#6b665d"
ACCENT_COLOUR = "#1f6aa5"
ACCENT_HOVER_COLOUR = "#144870"

UI_FONT = "Segoe UI"
LOG_FONT = ("Consolas", 10)


class FutoshikiApp(tk.Tk):
    """Sidebar of controls beside the board, built with plain ttk."""

    def __init__(self) -> None:
        super().__init__()
        self.title(WINDOW_TITLE)
        self.geometry(INITIAL_WINDOW_SIZE)
        self.minsize(*MINIMUM_WINDOW_SIZE)
        self.configure(background=WINDOW_COLOUR)

        self.puzzle: FutoshikiPuzzle | None = None
        self.background_solve: BackgroundSolve | None = None
        self._solve_in_progress = False

        self._configure_styles()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_board_area()
        self._show_status(NO_PUZZLE_STATUS_TEXT)
        self._refresh_button_states()

    # ------------------------------------------------------------------
    # Styling and layout
    # ------------------------------------------------------------------

    def _configure_styles(self) -> None:
        """Give the ttk widgets a flat look close to the main GUI."""
        style = ttk.Style(self)
        style.theme_use(TTK_THEME)
        style.configure("Sidebar.TFrame", background=SIDEBAR_COLOUR)
        style.configure("Board.TFrame", background=WINDOW_COLOUR)
        style.configure("Sidebar.TLabel", background=SIDEBAR_COLOUR,
                        foreground=TEXT_COLOUR, font=(UI_FONT, 10))
        style.configure("Title.TLabel", background=SIDEBAR_COLOUR,
                        foreground=TEXT_COLOUR, font=(UI_FONT, 20, "bold"))
        style.configure("Section.TLabel", background=SIDEBAR_COLOUR,
                        foreground=QUIET_TEXT_COLOUR,
                        font=(UI_FONT, 8, "bold"))
        style.configure("File.TLabel", background=SIDEBAR_COLOUR,
                        foreground=QUIET_TEXT_COLOUR, font=(UI_FONT, 9))
        style.configure("Status.TLabel", background=SIDEBAR_COLOUR,
                        font=(UI_FONT, 16, "bold"))
        style.configure("Sidebar.TRadiobutton", background=SIDEBAR_COLOUR,
                        foreground=TEXT_COLOUR, font=(UI_FONT, 10))
        style.map("Sidebar.TRadiobutton",
                  background=[("active", SIDEBAR_COLOUR)])
        style.configure("Accent.TButton", background=ACCENT_COLOUR,
                        foreground="white", borderwidth=0,
                        font=(UI_FONT, 10), padding=(10, 6))
        style.map("Accent.TButton",
                  background=[("disabled", "#9db7cc"),
                              ("active", ACCENT_HOVER_COLOUR)],
                  foreground=[("disabled", "#eef3f7")])
        style.configure("Solve.TButton", background=ACCENT_COLOUR,
                        foreground="white", borderwidth=0,
                        font=(UI_FONT, 11, "bold"), padding=(10, 9))
        style.map("Solve.TButton",
                  background=[("disabled", "#9db7cc"),
                              ("active", ACCENT_HOVER_COLOUR)],
                  foreground=[("disabled", "#eef3f7")])

    def _build_sidebar(self) -> None:
        sidebar = ttk.Frame(self, width=SIDEBAR_WIDTH, style="Sidebar.TFrame")
        sidebar.grid(row=0, column=0, sticky="nsw")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        padx = SIDEBAR_PADDING

        ttk.Label(sidebar, text="Futoshiki\nCSP Solver", justify="left",
                  style="Title.TLabel").grid(row=0, column=0, padx=padx,
                                             pady=(22, 14), sticky="w")

        self.load_button = ttk.Button(
            sidebar, text="Load Puzzle...", style="Accent.TButton",
            command=self._on_load_clicked,
        )
        self.load_button.grid(row=1, column=0, padx=padx, pady=(0, 4),
                              sticky="ew")
        self.file_label = ttk.Label(
            sidebar, text="No file selected", style="File.TLabel",
            wraplength=SIDEBAR_WIDTH - 2 * padx,
        )
        self.file_label.grid(row=2, column=0, padx=padx, pady=(0, 14),
                             sticky="ew")

        self._section_heading(sidebar, "Solver", row=3)
        self.solver_choice = tk.StringVar(value=AC3_SOLVER_NAME)
        for offset, solver_name in enumerate(
            (BASIC_SOLVER_NAME, AC3_SOLVER_NAME)
        ):
            ttk.Radiobutton(
                sidebar, text=solver_name, value=solver_name,
                variable=self.solver_choice, style="Sidebar.TRadiobutton",
            ).grid(row=4 + offset, column=0, padx=padx, pady=3, sticky="w")

        self._section_heading(sidebar, "Time-out (seconds)", row=6)
        self.timeout_entry = ttk.Entry(sidebar, font=(UI_FONT, 10))
        self.timeout_entry.insert(0, f"{DEFAULT_TIMEOUT_SECONDS:g}")
        self.timeout_entry.grid(row=7, column=0, padx=padx, pady=(0, 14),
                                sticky="ew", ipady=3)

        self.solve_button = ttk.Button(
            sidebar, text="Solve", style="Solve.TButton",
            command=self._on_solve_clicked,
        )
        self.solve_button.grid(row=8, column=0, padx=padx, pady=(0, 16),
                               sticky="ew")

        self._section_heading(sidebar, "Status", row=9)
        self.status_label = ttk.Label(sidebar, text="", style="Status.TLabel")
        self.status_label.grid(row=10, column=0, padx=padx, sticky="ew")
        self.nodes_label = ttk.Label(sidebar, text="", style="Sidebar.TLabel")
        self.nodes_label.grid(row=11, column=0, padx=padx, pady=(4, 0),
                              sticky="ew")
        self.runtime_label = ttk.Label(sidebar, text="",
                                       style="Sidebar.TLabel")
        self.runtime_label.grid(row=12, column=0, padx=padx, pady=(4, 0),
                                sticky="ew")
        self._clear_metrics()

        self._build_legend(sidebar, row=13)

    @staticmethod
    def _section_heading(parent, text: str, row: int) -> None:
        ttk.Label(parent, text=text.upper(), style="Section.TLabel").grid(
            row=row, column=0, padx=SIDEBAR_PADDING, pady=(4, 2), sticky="ew"
        )

    def _build_legend(self, parent, row: int) -> None:
        """Explain how givens and solver values are told apart."""
        palette = LIGHT_PALETTE
        legend = tk.Canvas(parent, width=SIDEBAR_WIDTH - 40, height=58,
                           highlightthickness=0, background=SIDEBAR_COLOUR)
        legend.grid(row=row, column=0, padx=SIDEBAR_PADDING, pady=(18, 0),
                    sticky="ew")
        legend_rows = (
            (4, palette["given_fill"], palette["given_text"], "bold",
             "Given (fixed) value"),
            (32, palette["cell_fill"], palette["solved_text"], "normal",
             "Value found by the solver"),
        )
        for top, fill, text_colour, weight, label in legend_rows:
            legend.create_rectangle(1, top, 23, top + 22, fill=fill,
                                    outline=palette["cell_outline"])
            legend.create_text(12, top + 11, text="5", fill=text_colour,
                               font=(UI_FONT, -14, weight))
            legend.create_text(34, top + 11, text=label, anchor="w",
                               fill=TEXT_COLOUR, font=(UI_FONT, -13))

    def _build_board_area(self) -> None:
        board_frame = ttk.Frame(self, style="Board.TFrame")
        board_frame.grid(row=0, column=1, sticky="nsew")
        board_frame.grid_columnconfigure(0, weight=1)
        board_frame.grid_rowconfigure(0, weight=1)

        self.board = PuzzleBoardCanvas(board_frame)
        self.board.grid(row=0, column=0, columnspan=2, sticky="nsew",
                        padx=12, pady=(12, 6))

        self.log_box = tk.Text(
            board_frame, height=8, font=LOG_FONT, wrap="word",
            background="white", foreground=TEXT_COLOUR, relief="flat",
            padx=8, pady=6,
        )
        log_scrollbar = ttk.Scrollbar(board_frame, orient="vertical",
                                      command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=log_scrollbar.set)
        self.log_box.grid(row=1, column=0, sticky="ew", padx=(12, 0),
                          pady=(0, 12))
        log_scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 12),
                           pady=(0, 12))
        self._log("Run log: every load and solve attempt is listed here.")

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def _on_load_clicked(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Open a Futoshiki puzzle",
            initialdir=(str(PUZZLE_DIRECTORY) if PUZZLE_DIRECTORY.is_dir()
                        else None),
            filetypes=[("Puzzle text files", "*.txt"), ("All files", "*.*")],
        )
        if file_path:  # Empty string means the user cancelled.
            self.load_puzzle_file(Path(file_path))

    def load_puzzle_file(self, file_path: Path) -> None:
        """Parse a file and show it, or explain why it was rejected."""
        self.file_label.configure(text=file_path.name)
        self._clear_metrics()
        try:
            self.puzzle = parse_puzzle_file(file_path)
        except PuzzleFormatError as error:
            self.puzzle = None
            self.board.clear_puzzle(REJECTED_FILE_MESSAGE)
            self._show_status(SolverStatus.INVALID_PUZZLE.value)
            self._log(f"Rejected {file_path.name}: "
                      f"{len(error.problems)} problem(s)")
            for problem in error.problems:
                self._log(f"    {problem}")
            messagebox.showerror(
                "Invalid puzzle",
                format_errors_for_dialog(file_path.name, error.problems),
                parent=self,
            )
        else:
            self.board.show_puzzle(self.puzzle)
            self._show_status(READY_STATUS_TEXT)
            self._log(
                f"Loaded {file_path.name}: {self.puzzle.size}x"
                f"{self.puzzle.size}, {len(self.puzzle.givens)} givens, "
                f"{len(self.puzzle.inequalities)} inequalities"
            )
        self._refresh_button_states()

    # ------------------------------------------------------------------
    # Solving
    # ------------------------------------------------------------------

    def _on_solve_clicked(self) -> None:
        text = self.timeout_entry.get()
        timeout_seconds = parse_timeout_text(text)
        if timeout_seconds is None:
            messagebox.showerror("Invalid time-out",
                                 invalid_timeout_message(text), parent=self)
            return
        if self.puzzle is not None:
            self.start_solve(self.solver_choice.get(), timeout_seconds)

    def start_solve(self, solver_name: str, timeout_seconds: float) -> None:
        """Run the chosen solver on a background thread."""
        self._solve_in_progress = True
        self._refresh_button_states()
        self.board.clear_solution()
        self._clear_metrics()
        self._show_status(SOLVING_STATUS_TEXT)
        self._log(f"Solving with {solver_name} "
                  f"(time-out {timeout_seconds:g} s)...")
        self.background_solve = BackgroundSolve(
            self.puzzle, solver_name, timeout_seconds
        )
        self.after(RESULT_POLL_INTERVAL_MS, self._check_for_result)

    def _check_for_result(self) -> None:
        """GUI thread: poll the worker until it has finished."""
        outcome = self.background_solve.poll()
        if outcome is None:
            self.after(RESULT_POLL_INTERVAL_MS, self._check_for_result)
            return

        self._solve_in_progress = False
        self._refresh_button_states()
        if isinstance(outcome, Exception):
            self._show_status(READY_STATUS_TEXT)
            self._log(f"Solver error: {outcome!r}")
            messagebox.showerror("Solver error", repr(outcome), parent=self)
            return
        self._show_result(outcome)

    def _show_result(self, result: SolverResult) -> None:
        """Display one finished attempt and print it to the console."""
        print(result.summary_line())  # Required console output.
        self._show_status(result.status.value)
        self.nodes_label.configure(
            text=f"Nodes visited:  {result.nodes_visited:,}"
        )
        self.runtime_label.configure(
            text=f"Runtime:  {result.runtime_seconds:.6f} s"
        )
        self._log(result.summary_line())

        if result.status is SolverStatus.SOLVED:
            self.board.show_solution(result.solution_grid)
            verdict = independent_check_text(self.puzzle, result)
            self._log(f"    Independent check: {verdict}")
            print(f"Independent check: {verdict}")

    # ------------------------------------------------------------------
    # Small helpers
    # ------------------------------------------------------------------

    def _refresh_button_states(self) -> None:
        busy = self._solve_in_progress
        self.load_button.state(["disabled"] if busy else ["!disabled"])
        can_solve = self.puzzle is not None and not busy
        self.solve_button.state(["!disabled"] if can_solve else ["disabled"])

    def _show_status(self, status_text: str) -> None:
        colour = STATUS_COLOURS.get(status_text,
                                    STATUS_COLOURS[READY_STATUS_TEXT])
        self.status_label.configure(text=status_text, foreground=colour)

    def _clear_metrics(self) -> None:
        self.nodes_label.configure(text="Nodes visited:  -")
        self.runtime_label.configure(text="Runtime:  -")

    def _log(self, line: str) -> None:
        self.log_box.insert("end", line + "\n")
        self.log_box.see("end")
