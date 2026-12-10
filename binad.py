import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from catalog import unpack


class Workbench:
    def __init__(self, root, catalog):
        self.root, self.catalog = root, catalog
        self.paths = []
        bar = ttk.Frame(root, padding=6)
        bar.pack(fill="x")
        for title, action in [("Import GeoJSON", self.ingest), ("Add review note", self.note),
                              ("Back up catalog", self.backup)]:
            ttk.Button(bar, text=title, command=action).pack(side="left", padx=2)
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(panes, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Source layers")
        panes.add(self.tree, weight=1)
        right = ttk.Frame(panes)
        panes.add(right, weight=4)
        self.canvas = tk.Canvas(right, bg="#edf0eb", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.info = tk.Text(right, height=7, wrap="word", padx=8, pady=6, state="disabled")
        self.info.pack(fill="x")
        self.status = tk.StringVar(value="Import a GeoJSON layer to review its geometry and provenance.")
        ttk.Label(root, textvariable=self.status, padding=5).pack(anchor="w")
        self.tree.bind("<<TreeviewSelect>>", self.select)
        self.canvas.bind("<Configure>", self.draw)
        self.refresh()

    def refresh(self, key=None):
        self.tree.delete(*self.tree.get_children())
        for i, name in self.catalog.layers():
            self.tree.insert("", "end", iid=str(i), text=name)
        items = self.tree.get_children()
        if items:
            self.tree.selection_set(str(key) if key else items[0])

    def ingest(self):
        path = filedialog.askopenfilename(filetypes=[("GeoJSON", "*.geojson *.json"), ("All files", "*")])
        if path:
            try:
                self.refresh(self.catalog.ingest(path))
            except Exception as exc:
                messagebox.showerror("Import failed", str(exc))

    def select(self, event=None):
        if not self.tree.selection():
            return
        raw, digest, added, notes = self.catalog.detail(self.tree.selection()[0])
        count, self.paths = unpack(raw)
        self.status.set(f"{count} features   |   WGS84 longitude / latitude   |   Layer extent")
        details = [f"Imported {added} UTC", f"SHA-256  {digest}"]
        details.extend(f"{date} UTC   {note}" for date, note in notes)
        self.info.configure(state="normal")
        self.info.delete("1.0", "end")
        self.info.insert("end", "\n".join(details))
        self.info.configure(state="disabled")
        self.draw()

    def draw(self, event=None):
        canvas = self.canvas
        canvas.delete("all")
        if not self.paths:
            return
        xs, ys = zip(*(p for path in self.paths for p in path))
        w, h = canvas.winfo_width(), canvas.winfo_height()
        scale = min(max(1, w-40)/max(1e-8, max(xs)-min(xs)), max(1, h-40)/max(1e-8, max(ys)-min(ys)))
        cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
        for path in self.paths:
            points = [(w/2+(x-cx)*scale, h/2-(y-cy)*scale) for x, y in path]
            if len(points) == 1:
                x, y = points[0]
                canvas.create_oval(x-3, y-3, x+3, y+3, fill="#21645b")
            else:
                canvas.create_line(points, fill="#21645b", width=2)

    def note(self):
        selection = self.tree.selection()
        if not selection:
            return messagebox.showinfo("Review note", "Select a source layer first.")
        note = simpledialog.askstring("Review note", "Observation about this source layer")
        if note and note.strip():
            self.catalog.annotate(selection[0], note)
            self.select()

    def backup(self):
        path = filedialog.asksaveasfilename(defaultextension=".sqlite3", title="Save a new catalog snapshot")
        if path:
            try:
                self.catalog.backup(path)
                self.status.set(f"Catalog snapshot saved to {path}")
            except Exception as exc:
                messagebox.showerror("Backup failed", str(exc))


if __name__ == "__main__":
    root = tk.Tk()
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or Path.home()/".local"/"share"
    from desktop import Desktop
    Desktop(root, Path(base) / "BINAD-PRE", Workbench)
    root.mainloop()
