"""Local geospatial evidence catalog."""
import hashlib
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path


def geometry_parts(geometry):
    """Yield connected sequences, preserving breaks between rings and lines."""
    depths = {"Point": 0, "MultiPoint": 1, "LineString": 1, "MultiLineString": 2,
              "Polygon": 2, "MultiPolygon": 3}
    kind = geometry["type"]
    if kind not in depths or "crs" in geometry:
        raise ValueError("Unsupported geometry or coordinate reference declaration")

    def visit(coords, depth):
        if not isinstance(coords, list) or not coords:
            raise ValueError("Empty or malformed coordinates")
        if depth == 0:
            if len(coords) not in (2, 3) or any(type(v) not in (int, float) or not math.isfinite(v) for v in coords):
                raise ValueError("Expected a finite longitude and latitude")
            x, y = coords[:2]
            if abs(x) > 180 or abs(y) > 90:
                raise ValueError("Position outside WGS84 longitude/latitude bounds")
            return [(x, y)]
        return [visit(child, depth - 1) for child in coords]

    coords = visit(geometry["coordinates"], depths[kind])
    if kind == "Point":
        return [coords]
    if kind == "MultiPoint":
        return coords
    if kind == "MultiPolygon":
        rings = [ring for polygon in coords for ring in polygon]
    elif kind in ("Polygon", "MultiLineString"):
        rings = coords
    else:
        rings = [coords]
    paths = [[point[0] for point in ring] for ring in rings]
    for path in paths:
        if len(path) < 2 or ("Polygon" in kind and (len(path) < 4 or path[0] != path[-1])):
            raise ValueError("Incomplete line or unclosed polygon ring")
    return paths


def unpack(raw):
    data = json.loads(raw)
    if data["type"] != "FeatureCollection" or "crs" in data:
        raise ValueError("Choose a WGS84 GeoJSON FeatureCollection")
    features = data["features"]
    if not isinstance(features, list) or not features:
        raise ValueError("The collection needs at least one feature")
    parts = []
    for f in features:
        if f["type"] != "Feature" or "crs" in f:
            raise ValueError("Invalid feature or coordinate reference declaration")
        parts.extend(geometry_parts(f["geometry"]))
    return len(features), parts


class Catalog:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS layer(
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, digest TEXT UNIQUE NOT NULL,
                count INTEGER NOT NULL, source BLOB NOT NULL, added TEXT DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("""CREATE TABLE IF NOT EXISTS review(
                id INTEGER PRIMARY KEY, layer INTEGER NOT NULL REFERENCES layer(id),
                note TEXT NOT NULL, added TEXT DEFAULT CURRENT_TIMESTAMP)""")

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def ingest(self, path):
        with Path(path).open("rb") as stream:
            raw = stream.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError("This viewer accepts layers up to 4 MB")
        count, _ = unpack(raw)
        digest = hashlib.sha256(raw).hexdigest()
        with closing(self.connect()) as db, db:
            db.execute("INSERT OR IGNORE INTO layer(name,digest,count,source) VALUES(?,?,?,?)",
                       (Path(path).name, digest, count, raw))
            return db.execute("SELECT id FROM layer WHERE digest=?", (digest,)).fetchone()[0]

    def layers(self):
        with closing(self.connect()) as db:
            return db.execute("SELECT id,name FROM layer ORDER BY id").fetchall()

    def detail(self, key):
        with closing(self.connect()) as db:
            row = db.execute("SELECT source,digest,added FROM layer WHERE id=?", (key,)).fetchone()
            notes = db.execute("SELECT added,note FROM review WHERE layer=? ORDER BY id", (key,)).fetchall()
        return (*row, notes)

    def annotate(self, key, note):
        if not note.strip():
            raise ValueError("Enter a review note")
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO review(layer,note) VALUES(?,?)", (key, note.strip()))

    def backup(self, target):
        # Exclusive creation protects existing files, including the live catalog.
        with Path(target).open("xb"):
            pass
        try:
            with closing(self.connect()) as src, closing(sqlite3.connect(target)) as dst:
                src.backup(dst)
        except Exception:
            Path(target).unlink()
            raise
