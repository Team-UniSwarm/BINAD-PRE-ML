import getpass
import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from project import Project, SECTIONS, TITLES


class Desktop:
    def __init__(self, root, base, viewer):
        self.root, self.base, self.viewer = root, base, viewer
        self.project = Project(base / "catalog.sqlite3")
        root.title("BINAD-PRE | Project review")
        root.geometry("1140x720")
        root.report_callback_exception = lambda kind, error, trace: messagebox.showerror("Operation failed", str(error), parent=root)
        shell = ttk.Panedwindow(root, orient="horizontal")
        shell.pack(fill="both", expand=True)
        self.nav = tk.Listbox(shell, width=32, exportselection=False, activestyle="none", selectmode="browse")
        shell.add(self.nav, weight=0)
        self.page = ttk.Frame(shell, padding=12)
        shell.add(self.page, weight=1)
        for index in range(1, 17):
            self.nav.insert("end", f"{index:02}   {TITLES[index]}")
        self.nav.bind("<<ListboxSelect>>", self.navigate)
        self.show(1)

    def navigate(self, event):
        if self.nav.curselection():
            self.show(self.nav.curselection()[0]+1)

    def show(self, section):
        for child in self.page.winfo_children():
            child.destroy()
        self.nav.selection_clear(0, "end")
        self.nav.selection_set(section-1)
        ttk.Label(self.page, text=TITLES[section], font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        uuid, name, owner = self.project.identity()
        ttk.Label(self.page, text=f"{name}   /   {owner}", padding=(0, 4)).pack(anchor="w")
        ttk.Separator(self.page).pack(fill="x", pady=6)
        if section == 1:
            self.workspace(uuid)
        elif section == 3:
            self.viewer(self.page, self.project)
        elif section == 15:
            self.validation()
        elif section == 16:
            self.archive()
        else:
            self.editor(section)

    def buttons(self, actions):
        bar = ttk.Frame(self.page)
        bar.pack(fill="x", pady=6)
        for name, action in actions:
            ttk.Button(bar, text=name, command=action).pack(side="left", padx=2)

    def workspace(self, uuid):
        ttk.Label(self.page, text=f"Project ID   {uuid}\nStorage   {self.project.path}", wraplength=700).pack(anchor="w")
        self.buttons([("New project", self.new), ("Open project", self.open), ("Edit metadata", self.metadata)])
        ttk.Label(self.page, text="Revision history").pack(anchor="w", pady=6)
        self.table(["Revision", "UTC", "Change"], self.project.history())

    def new(self):
        path = filedialog.asksaveasfilename(title="Create project", defaultextension=".sqlite3")
        if path:
            with Path(path).open("xb"):
                pass
            self.project = Project(path)
            self.show(1)
            self.metadata()

    def open(self):
        path = filedialog.askopenfilename(title="Open project or catalog snapshot", filetypes=[("SQLite database", "*.sqlite3")])
        if path:
            from project import open_existing
            self.project = open_existing(path)
            self.show(1)

    def metadata(self):
        _, name, owner = self.project.identity()
        name = simpledialog.askstring("Project", "Project name", initialvalue=name)
        if name:
            owner = simpledialog.askstring("Project", "Project owner", initialvalue=owner)
            if owner:
                self.project.rename(name, owner)
                self.show(1)

    def table(self, columns, rows):
        frame = ttk.Frame(self.page)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        tree.grid(row=0, column=0, sticky="nsew")
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=145, minwidth=80)
        for row in rows:
            tree.insert("", "end", values=row)
        for orient, command, pos, sticky in [("horizontal", tree.xview, (1, 0), "ew"), ("vertical", tree.yview, (0, 1), "ns")]:
            scroll = ttk.Scrollbar(frame, orient=orient, command=command)
            scroll.grid(row=pos[0], column=pos[1], sticky=sticky)
            tree.configure(**{("x" if orient == "horizontal" else "y")+"scrollcommand": scroll.set})
        return tree

    def editor(self, section):
        _, labels, choices = SECTIONS[section]
        grid = ttk.Frame(self.page)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        layers = {"No source": None, **{f"{i} · {name}": i for i, name in self.project.layers()}}
        fields = {}
        for index, label in enumerate([*labels, "Source layer", "Reviewer"]):
            ttk.Label(grid, text=label).grid(row=index, column=0, sticky="w", padx=(0, 12))
            opts = list(layers) if label == "Source layer" else choices.get(label)
            if opts:
                control = ttk.Combobox(grid, values=opts, state="readonly")
                control.current(0)
            else:
                control = ttk.Entry(grid)
                if label == "Reviewer":
                    control.insert(0, getpass.getuser())
            control.grid(row=index, column=1, sticky="ew", pady=3)
            fields[label] = control

        def save():
            self.project.add(section, {k: fields[k].get() for k in labels}, layers[fields["Source layer"].get()], fields["Reviewer"].get())
            self.show(section)

        actions = [("Add record", save)]
        if section == 4:
            actions.append(("Inspect elevation grid", self.terrain))
        if section == 2:
            def extent():
                key = layers[fields["Source layer"].get()]
                if not key:
                    raise ValueError("Select a source layer")
                from catalog import unpack
                _, paths = unpack(self.project.detail(key)[0])
                xs, ys = zip(*(point for path in paths for point in path))
                messagebox.showinfo("Source extent · WGS84 degrees",
                                    f"Longitude  {min(xs):.6f} to {max(xs):.6f}\nLatitude  {min(ys):.6f} to {max(ys):.6f}")
            actions.append(("Inspect source extent", extent))
        self.buttons(actions)
        rows = [(*[values[k] for k in labels], name or "—", actor, added)
                for _, values, name, actor, added in self.project.records(section)]
        self.table([*labels, "Source", "Reviewer", "UTC"], rows)

    def terrain(self):
        from terrain import summarize
        path = filedialog.askopenfilename(filetypes=[("ESRI ASCII grid", "*.asc"), ("All files", "*")])
        if path:
            result = summarize(path)
            summary = json.dumps(result, indent=2)
            if messagebox.askyesno("Save terrain statistics?", summary):
                self.project.add(4, {"Dataset": result["file"], "Environmental subject": "Terrain",
                                    "Known limitations": "Source units and datum unverified. " + summary},
                                 None, getpass.getuser())
                self.show(4)

    def validation(self):
        def run():
            self.project.check()
            self.show(15)
        self.buttons([("Check project data", run)])
        last = self.project.last_check()
        if last:
            rev, raw, current = last
            ttk.Label(self.page, text=f"Revision {rev}   ·   " + ("Current" if current else "Stale — run again")).pack(anchor="w")
            issues = json.loads(raw)
            self.table(["Project data findings"], [(issue,) for issue in issues] or [("No data checks flagged an issue",)])
        else:
            ttk.Label(self.page, text="No project data check recorded.").pack(anchor="w")

    def archive(self):
        def export():
            path = filedialog.asksaveasfilename(title="Save review archive", defaultextension=".zip")
            if path:
                self.project.export(path)
                messagebox.showinfo("Review archive saved", path)
        def debrief():
            note = simpledialog.askstring("Debrief", "Review observation")
            if note and note.strip():
                self.project.debrief(note, getpass.getuser())
                self.show(16)
        self.buttons([("Export evidence ZIP", export), ("Record debrief", debrief)])
        self.table(["Revision", "UTC", "Event"], self.project.history())
