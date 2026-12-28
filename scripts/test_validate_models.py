import struct
import tempfile
import unittest
from pathlib import Path

from validate_models import inspect_mesh


def tetra(size=1.0):
    a, b, c, d = (0, 0, 0), (size, 0, 0), (0, size, 0), (0, 0, size)
    return [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]


class MeshValidationTests(unittest.TestCase):
    def inspect(self, faces):
        data = b"\0" * 80 + struct.pack("<I", len(faces))
        for face in faces:
            data += struct.pack("<12fH", 0, 0, 0, *(v for p in face for v in p), 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mesh.stl"
            path.write_bytes(data)
            return inspect_mesh(path)

    def test_closed_tetra(self):
        result = self.inspect(tetra())
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["dimensions_mm"], [1, 1, 1])
        self.assertAlmostEqual(result["signed_volume_mm3"], 1 / 6)

    def test_open_mesh(self):
        self.assertTrue(any("open boundary" in e for e in self.inspect(tetra()[:-1])["errors"]))

    def test_wrong_winding(self):
        faces = tetra()
        faces[0] = faces[0][::-1]
        self.assertTrue(any("winding" in e for e in self.inspect(faces)["errors"]))

    def test_inverted_mesh(self):
        self.assertTrue(any("Non-positive" in e for e in self.inspect([f[::-1] for f in tetra()])["errors"]))

    def test_duplicate_triangle(self):
        faces = tetra()
        self.assertTrue(any("duplicate" in e for e in self.inspect(faces + faces[:1])["errors"]))

    def test_degenerate_triangle(self):
        faces = tetra()
        faces += [((0, 0, 0), (1, 0, 0), (2, 0, 0))]
        self.assertTrue(any("degenerate" in e for e in self.inspect(faces)["errors"]))

    def test_nonmanifold_edge(self):
        faces = tetra()
        faces += [((0, 0, 0), (1, 0, 0), (0, -1, 0))]
        self.assertTrue(any("non-manifold edges" in e for e in self.inspect(faces)["errors"]))

    def test_nonmanifold_vertex(self):
        # Two closed shells touch at just one vertex.
        faces = tetra() + [f[::-1] for f in tetra(-1)]
        self.assertTrue(any("non-manifold vertices" in e for e in self.inspect(faces)["errors"]))

    def test_oversized_is_warning(self):
        result = self.inspect(tetra(257))
        self.assertEqual(result["status"], "warning")
        self.assertTrue(result["warnings"])


if __name__ == "__main__":
    unittest.main()
