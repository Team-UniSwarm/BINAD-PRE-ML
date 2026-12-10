import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from catalog import Catalog
from project import Project, SECTIONS, open_existing
from terrain import summarize


class ReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.project = Project(self.folder/"review.sqlite3")
        self.file = self.folder/"area.geojson"
        self.file.write_text(json.dumps({"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon",
             "coordinates": [[[1, 2], [2, 2], [1, 1], [1, 2]]]}}]}))
        self.key = self.project.ingest(self.file)

    def test_sections_and_revision(self):
        self.project.rename("Exercise", "Owner")
        for section, (_, labels, choices) in SECTIONS.items():
            fields = {label: choices.get(label, ["Sample"])[0] for label in labels}
            if section == 7:
                fields["Expiry date"] = "2000-01-01"
            self.project.add(section, fields, self.key, "Tester")
            self.assertEqual(self.project.records(section)[0][1], fields)
        rev, findings = self.project.check()
        self.assertEqual(findings, ["Expired certificate: Sample"])
        self.assertTrue(self.project.last_check()[2])
        self.project.debrief("Reviewed", "Tester")
        self.assertFalse(self.project.last_check()[2])
        self.assertGreater(self.project.history()[0][0], rev)

    def test_legacy_and_archives(self):
        old = Catalog(self.folder/"old.sqlite3")
        old.ingest(self.file)
        old.annotate(1, "Initial review")
        upgraded = open_existing(old.path)
        self.assertEqual(upgraded.detail(1)[3][0][1], "Initial review")
        archive = self.folder/"review.zip"
        upgraded.export(archive)
        with zipfile.ZipFile(archive) as z:
            manifest = json.loads(z.read("manifest.json"))
            self.assertEqual(z.read(manifest["sources"][0]["member"]), self.file.read_bytes())
            self.assertEqual(manifest["review"][0]["note"], "Initial review")
        with self.assertRaises(FileExistsError):
            upgraded.export(archive)

    def test_rejection_is_atomic(self):
        before = self.project.history()
        with self.assertRaises(ValueError):
            self.project.add(2, {"Area label": "A", "Vertical reference": "Unknown",
                                 "Coordinate uncertainty": "Unknown"}, None, "Reviewer")
        self.assertEqual(self.project.history(), before)
        self.assertEqual(self.key, self.project.ingest(self.file))
        self.assertEqual(self.project.history(), before)

    def test_grid(self):
        path = self.folder/"grid.asc"
        path.write_text("ncols 2\nnrows 2\nxllcorner 0\nyllcorner 0\ncellsize 1\nNODATA_value -9999\n1 2\n3 -9999\n")
        result = summarize(path)
        self.assertEqual((result["mean"], result["nodata"]), (2, 1))
        path.write_text(path.read_text()+"4 5\n")
        with self.assertRaises(ValueError):
            summarize(path)
