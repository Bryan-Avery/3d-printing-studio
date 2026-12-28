import struct
import tempfile
import unittest
from pathlib import Path

from export_stl import validate_stl


class ValidateSTLTests(unittest.TestCase):
    def validate(self, payload):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.stl"
            path.write_bytes(payload)
            return validate_stl(path)

    def triangle(self, number=1.0):
        return struct.pack("<12fH", 0, 0, 1, 0, 0, 0, number, 0, 0, 0, 1, 0, 0)

    def payload(self, count, body=b""):
        return b"\0" * 80 + struct.pack("<I", count) + body

    def test_valid_binary(self):
        self.assertEqual(self.validate(self.payload(1, self.triangle())), 1)

    def test_empty(self):
        with self.assertRaises(ValueError):
            self.validate(self.payload(0))

    def test_truncated_header(self):
        with self.assertRaises(ValueError):
            self.validate(b"\0" * 83)

    def test_truncated_triangle(self):
        with self.assertRaises(ValueError):
            self.validate(self.payload(1, self.triangle()[:-1]))

    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            self.validate(self.payload(1, self.triangle(float("nan"))))


if __name__ == "__main__":
    unittest.main()
