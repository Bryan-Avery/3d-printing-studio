import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from package_release import package_all
from build_blender_models import model_files


class MulticolourPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.input = root / "input"
        self.output = root / "output"
        self.licence = root / "LICENSE"
        self.licence.write_text("Test licence")
        self.directory = self.input / "multicolour-models/swimtayka/wave-rider"
        self.directory.mkdir(parents=True)
        self.manifest = {"schema": 1, "assembly": "duck.3mf", "source": "duck.blend",
                         "preview": "duck.png", "parts": [
                             {"name": "navy", "file": "parts/navy.stl"},
                             {"name": "lime", "file": "parts/lime.stl"}]}
        (self.directory / "blender-model.json").write_text(json.dumps(self.manifest))
        (self.directory / "README.md").write_text("Test model")
        for rel in model_files(self.manifest):
            dest = self.directory / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"test artifact")
        self.report = {"status": "passed", "assembly": {"surface_components": 1},
                       "parts": {p["file"]: {"status": "passed", "errors": []}
                                 for p in self.manifest["parts"]}}
        self.write_report()

    def write_report(self):
        (self.directory / "validation.json").write_text(json.dumps(self.report))

    def test_multicolour_release(self):
        assets = package_all(self.input, self.output, "0.2.0", self.licence)
        direct, archive_path = assets
        self.assertEqual(direct.name, "swimtayka-wave-rider-v0.2.0.3mf")
        self.assertEqual(direct.read_bytes(), (self.directory / "duck.3mf").read_bytes())
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIn("swimtayka/wave-rider/parts/navy.stl", archive.namelist())
            self.assertIn("swimtayka/wave-rider/validation.json", archive.namelist())
            self.assertIn("LICENSE", archive.namelist())
        checksums = (self.output / "SHA256SUMS.txt").read_text()
        for asset in assets:
            self.assertIn(hashlib.sha256(asset.read_bytes()).hexdigest() + "  " + asset.name, checksums)

    def test_optional_direct_preview(self):
        self.manifest["publish_preview"] = True
        (self.directory / "blender-model.json").write_text(json.dumps(self.manifest))
        assets = package_all(self.input, self.output, "0.2.0", self.licence)
        preview = self.output / "swimtayka-wave-rider-v0.2.0.png"
        self.assertIn(preview, assets)
        self.assertEqual(preview.read_bytes(), (self.directory / "duck.png").read_bytes())

    def test_disconnected_part(self):
        self.report["assembly"]["surface_components"] = 2
        self.write_report()
        with self.assertRaises(ValueError):
            package_all(self.input, self.output, "0.2.0", self.licence)

    def test_failed_part(self):
        self.report["parts"]["parts/lime.stl"]["status"] = "failed"
        self.write_report()
        with self.assertRaises(ValueError):
            package_all(self.input, self.output, "0.2.0", self.licence)

    def test_missing_artifact(self):
        (self.directory / "duck.png").unlink()
        with self.assertRaises(ValueError):
            package_all(self.input, self.output, "0.2.0", self.licence)

    def test_combined_release(self):
        for artifact, filename in (("stl-models", "cube.stl"), ("model-previews", "cube.png")):
            dest = self.input / artifact / filename
            dest.parent.mkdir(parents=True)
            dest.write_bytes(b"test artifact")
        report = self.input / "model-validation/report.json"
        report.parent.mkdir()
        report.write_text(json.dumps({"counts": {"failed": 0},
            "models": [{"model": "cube.stl", "status": "passed", "errors": []}]}))
        assets = package_all(self.input, self.output, "0.2.0", self.licence)
        self.assertEqual(len(assets), 5)
        self.assertIn("stl-models-v0.2.0.zip", {a.name for a in assets})
        self.assertIn("multicolour-models-v0.2.0.zip", {a.name for a in assets})
        self.assertEqual(len((self.output / "SHA256SUMS.txt").read_text().splitlines()), 5)

if __name__ == "__main__":
    unittest.main()

