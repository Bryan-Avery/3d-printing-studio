import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from package_release import package, read_version


class ReleasePackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.input = self.root / "input"
        self.output = self.root / "output"
        self.licence = self.root / "LICENSE"
        self.licence.write_text("Test licence")
        for artifact, filename in (("stl-models", "calibration/cube.stl"),
                                   ("model-previews", "calibration/cube.png")):
            path = self.input / artifact / filename
            path.parent.mkdir(parents=True)
            path.write_bytes(b"test artifact")
        self.report = self.input / "model-validation" / "report.json"
        self.report.parent.mkdir()
        self.data = {"counts": {"failed": 0},
                     "models": [{"model": "calibration/cube.stl",
                                 "status": "passed", "errors": []}]}
        self.report.write_text(json.dumps(self.data))

    def test_package_and_checksum(self):
        stl, previews, report = package(self.input, self.output, "0.1.0", self.licence)
        self.assertEqual(stl.name, "stl-models-v0.1.0.zip")
        with zipfile.ZipFile(stl) as archive:
            self.assertEqual(archive.namelist(), ["calibration/cube.stl", "LICENSE"])
        with zipfile.ZipFile(previews) as archive:
            self.assertEqual(archive.namelist(), ["calibration/cube.png", "LICENSE"])
        self.assertEqual(report.read_bytes(), self.report.read_bytes())
        checksums = (self.output / "SHA256SUMS.txt").read_text()
        self.assertIn(hashlib.sha256(stl.read_bytes()).hexdigest() + "  " + stl.name, checksums)

    def test_missing_preview(self):
        (self.input / "model-previews/calibration/cube.png").unlink()
        with self.assertRaises(ValueError):
            package(self.input, self.output, "0.1.0", self.licence)

    def test_failed_model(self):
        self.data["models"][0]["status"] = "failed"
        self.report.write_text(json.dumps(self.data))
        with self.assertRaises(ValueError):
            package(self.input, self.output, "0.1.0", self.licence)

    def test_version(self):
        version = self.root / "VERSION"
        version.write_text("0.1.0\n")
        self.assertEqual(read_version(version), "0.1.0")
        version.write_text("$(bad)")
        with self.assertRaises(ValueError):
            read_version(version)


if __name__ == "__main__":
    unittest.main()
