"""Start the Futoshiki CSP Solver window.

Uses only the Python standard library (Tkinter), so nothing needs
installing. Run from the project root:

    python main.py
"""

from futoshiki_gui.main_window import FutoshikiApp


def main() -> None:
    """Create the window and hand control to Tkinter's event loop."""
    app = FutoshikiApp()
    app.mainloop()


if __name__ == "__main__":
    main()
