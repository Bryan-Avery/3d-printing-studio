import struct
import tempfile
import unittest
from pathlib import Path

from build_blender_models import check_connected, safe_relative, model_files


def write_stl(path, vertices):
    # Only used by connectivity test, not closed-mesh validation.
    path.write_bytes(b"\0" * 80 + struct.pack("<I12fH", 1, 0, 0, 1,
                     *(coordinate for vertex in vertices for coordinate in vertex), 0))


class BlenderAssemblyTests(unittest.TestCase):
    def test_contiguous_colour_regions(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b = Path(tmp)/"a.stl",Path(tmp)/"b.stl"
            write_stl(a, [(0,0,0),(1,0,0),(0,1,0)])
            write_stl(b, [(0,0,0),(1,0,0),(0,-1,0)])
            self.assertEqual(check_connected([a,b])["surface_components"],1)

    def test_disconnected_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b = Path(tmp)/"a.stl",Path(tmp)/"b.stl"
            write_stl(a, [(0,0,0),(1,0,0),(0,1,0)])
            write_stl(b, [(10,0,0),(11,0,0),(10,1,0)])
            with self.assertRaises(ValueError):
                check_connected([a,b])

    def test_manifest_path_traversal(self):
        with self.assertRaises(ValueError):
            safe_relative("../outside.stl")

    def test_duplicate_parts(self):
        with self.assertRaises(ValueError):
            model_files({"schema":1,"parts":[{"name":"a","file":"a.stl"},{"name":"a","file":"b.stl"}],
                         "assembly":"a.3mf","source":"a.blend","preview":"a.png"})


if __name__ == "__main__":
    unittest.main()
