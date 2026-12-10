"""Open every screen on a desktop runner; propagate Tk callback failures."""
import tempfile
import tkinter as tk
from pathlib import Path
from binad import Workbench
from desktop import Desktop


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = tk.Tk()
        try:
            app = Desktop(root, Path(folder), Workbench)
            errors = []
            root.report_callback_exception = lambda typ, err, tb: errors.append(err)
            for section in range(1, 17):
                app.show(section)
                root.update()
                assert app.nav.curselection() == (section-1,)
            if errors:
                raise errors[0]
        finally:
            root.destroy()


if __name__ == "__main__":
    main()
