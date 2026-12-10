"""Project-scoped review data and offline integrity checks."""
import datetime as dt
import hashlib
import json
import sqlite3
import uuid
import zipfile
from contextlib import closing
from pathlib import Path

from catalog import Catalog

# Each record represents a human review. Choices are enforced in storage services.
SECTIONS = {
    2: ("Area of interest", ["Area label", "Vertical reference", "Coordinate uncertainty"], {"Vertical reference": ["Unknown", "Ellipsoidal", "Orthometric"]}),
    4: ("Terrain and environment", ["Dataset", "Environmental subject", "Known limitations"], {"Environmental subject": ["Terrain", "Weather", "Water", "Vegetation", "Other"]}),
    5: ("Boundary review", ["Restriction", "Issuing authority", "Permission status"], {"Permission status": ["Unknown", "Pending", "Documented", "Expired"]}),
    6: ("Fleet inventory", ["Vehicle identifier", "Hardware revision", "Inspection status"], {"Inspection status": ["Unverified", "Inspected", "Maintenance required"]}),
    7: ("Sensor calibration", ["Sensor serial", "Certificate reference", "Expiry date"], {}),
    8: ("Sector review", ["Sector label", "Review owner", "Boundary comments"], {}),
    9: ("Coverage evidence", ["Area label", "Search evidence", "Survey evidence"], {"Search evidence": ["Unknown", "Incomplete", "Reviewed"], "Survey evidence": ["Unknown", "Incomplete", "Reviewed"]}),
    10: ("Observation review", ["Observation reference", "Reviewer", "Evidence status"], {"Evidence status": ["Unreviewed", "Inconclusive", "Corroborated", "Rejected"]}),
    11: ("Delivery policy review", ["Policy reference", "Responsible reviewer", "Review status"], {"Review status": ["Pending", "Reviewed", "Needs revision"]}),
    12: ("Coordination review", ["Review item", "Responsible team", "Disposition"], {"Disposition": ["Open", "Acknowledged", "Closed"]}),
    13: ("Communications and offline policy", ["Contact role", "Offline procedure", "Verification"], {"Verification": ["Unknown", "Untested", "Tabletop reviewed"]}),
    14: ("Contingency and recovery", ["Scenario", "Response procedure", "Exercise status"], {"Exercise status": ["Unexercised", "Tabletop reviewed", "Follow-up required"]}),
}
TITLES = {1: "Workspace", 3: "Source catalog", 15: "Validation", 16: "Archive and debrief",
          **{key: item[0] for key, item in SECTIONS.items()}}


class Project(Catalog):
    def __init__(self, path):
        super().__init__(path)
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS identity(id INTEGER PRIMARY KEY CHECK(id=1),
                    uuid TEXT UNIQUE NOT NULL, name TEXT NOT NULL, owner TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS entry(id INTEGER PRIMARY KEY, section INTEGER NOT NULL,
                    fields TEXT NOT NULL, layer INTEGER REFERENCES layer(id), actor TEXT NOT NULL,
                    added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS journal(revision INTEGER PRIMARY KEY, event TEXT NOT NULL,
                    added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS validation(revision INTEGER NOT NULL, report TEXT NOT NULL,
                    added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            """)
            for table in ("entry", "layer", "review", "identity"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS audit_{table} AFTER INSERT ON {table}
                            BEGIN INSERT INTO journal(event) VALUES('{table} added ' || NEW.id); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS audit_metadata AFTER UPDATE ON identity
                       BEGIN INSERT INTO journal(event) VALUES('Project metadata changed'); END""")
            db.execute("INSERT OR IGNORE INTO identity VALUES(1,?,?,?)",
                       (str(uuid.uuid4()), self.path.stem, "Unassigned"))

    def identity(self):
        with closing(self.connect()) as db:
            return db.execute("SELECT uuid,name,owner FROM identity").fetchone()

    def rename(self, name, owner):
        if not name.strip() or not owner.strip():
            raise ValueError("Enter a project name and owner")
        with closing(self.connect()) as db, db:
            db.execute("UPDATE identity SET name=?, owner=? WHERE id=1", (name.strip(), owner.strip()))

    def add(self, section, fields, layer, actor):
        _, labels, choices = SECTIONS[section]
        if set(fields) != set(labels) or not actor.strip():
            raise ValueError("Missing fields or reviewer")
        fields = {label: fields[label].strip() for label in labels}
        if any(not value for value in fields.values()):
            raise ValueError("Complete every field")
        for label, options in choices.items():
            if fields[label] not in options:
                raise ValueError(f"Invalid {label}")
        if section == 7:
            dt.date.fromisoformat(fields["Expiry date"])
        with closing(self.connect()) as db, db:
            if section == 2:
                row = db.execute("SELECT source FROM layer WHERE id=?", (layer,)).fetchone()
                if not row or any(f["geometry"]["type"] not in ("Polygon", "MultiPolygon")
                                  for f in json.loads(row[0])["features"]):
                    raise ValueError("Select a source containing only polygons for this area")
            db.execute("INSERT INTO entry(section,fields,layer,actor) VALUES(?,?,?,?)",
                       (section, json.dumps(fields), layer, actor.strip()))

    def records(self, section):
        with closing(self.connect()) as db:
            return [(key, json.loads(fields), name, actor, added) for key, fields, name, actor, added
                    in db.execute("""SELECT entry.id,fields,layer.name,actor,entry.added FROM entry
                                  LEFT JOIN layer ON layer.id=entry.layer WHERE section=? ORDER BY entry.id DESC""", (section,))]

    def history(self):
        with closing(self.connect()) as db:
            return db.execute("SELECT revision,added,event FROM journal ORDER BY revision DESC").fetchall()

    def check(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            revision = db.execute("SELECT max(revision) FROM journal").fetchone()[0]
            issues = []
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
                issues.append("Catalog integrity error")
            if db.execute("SELECT owner FROM identity").fetchone()[0] == "Unassigned":
                issues.append("Project owner unassigned")
            if not db.execute("SELECT 1 FROM layer").fetchone():
                issues.append("No geospatial sources")
            for name, digest, raw in db.execute("SELECT name,digest,source FROM layer"):
                if hashlib.sha256(raw).hexdigest() != digest:
                    issues.append(f"Source digest mismatch: {name}")
            present = {row[0] for row in db.execute("SELECT DISTINCT section FROM entry")}
            issues.extend(f"No records: {TITLES[key]}" for key in SECTIONS if key not in present)
            for (fields,) in db.execute("SELECT fields FROM entry WHERE section=7"):
                data = json.loads(fields)
                if dt.date.fromisoformat(data["Expiry date"]) < dt.date.today():
                    issues.append(f"Expired certificate: {data['Certificate reference']}")
            db.execute("INSERT INTO validation(revision,report) VALUES(?,?)", (revision, json.dumps(issues)))
            return revision, issues

    def last_check(self):
        with closing(self.connect()) as db:
            return db.execute("""SELECT revision,report,revision=(SELECT max(revision) FROM journal)
                              FROM validation ORDER BY rowid DESC LIMIT 1""").fetchone()

    def export(self, target):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            manifest = {"format": "binad-review-1", "project": db.execute("SELECT uuid,name,owner FROM identity").fetchone(),
                        "revision": db.execute("SELECT max(revision) FROM journal").fetchone()[0], "sources": []}
            with Path(target).open("xb") as stream:
                try:
                    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
                        for key, name, digest, raw in db.execute("SELECT id,name,digest,source FROM layer ORDER BY id"):
                            if hashlib.sha256(raw).hexdigest() != digest:
                                raise ValueError(f"Digest mismatch: {name}")
                            member = f"sources/{key}.geojson"
                            archive.writestr(member, raw)
                            manifest["sources"].append(dict(id=key, name=name, member=member, sha256=digest))
                        for table in ("entry", "review", "journal", "validation"):
                            cursor = db.execute(f"SELECT * FROM {table} ORDER BY rowid")
                            columns = [item[0] for item in cursor.description]
                            manifest[table] = [dict(zip(columns, row)) for row in cursor]
                        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
                except BaseException:
                    stream.close()
                    Path(target).unlink()
                    raise

    def debrief(self, note, actor):
        if not note.strip() or not actor.strip():
            raise ValueError("Enter a debrief observation and reviewer")
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO journal(event) VALUES(?)", (f"Debrief by {actor}: {note.strip()}",))


def open_existing(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)) as db:
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"layer", "review"} <= names:
            raise ValueError("Select a BINAD project or source catalog")
        db.execute("SELECT id,name,digest,count,source,added FROM layer LIMIT 0")
        db.execute("SELECT id,layer,note,added FROM review LIMIT 0")
    return Project(path)
