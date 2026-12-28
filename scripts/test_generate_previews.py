import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from generate_previews import PNG_SIGNATURE, validate_png


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def tiny_png():
    return (PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\x10\x80\x90"))
            + chunk(b"IEND", b""))


class PreviewValidationTests(unittest.TestCase):
    def validate(self, payload, width=1):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preview.png"
            path.write_bytes(payload)
            validate_png(path, width, 1)

    def test_valid_png(self):
        self.validate(tiny_png())

    def test_wrong_dimensions(self):
        with self.assertRaises(ValueError):
            self.validate(tiny_png(), 2)

    def test_truncated_png(self):
        with self.assertRaises(ValueError):
            self.validate(tiny_png()[:-6])

    def test_corrupt_checksum(self):
        corrupted = bytearray(tiny_png())
        corrupted[30] ^= 1
        with self.assertRaises(ValueError):
            self.validate(corrupted)

    def test_missing_image_data(self):
        header = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        with self.assertRaises(ValueError):
            self.validate(PNG_SIGNATURE + header + chunk(b"IEND", b""))


if __name__ == "__main__":
    unittest.main()
