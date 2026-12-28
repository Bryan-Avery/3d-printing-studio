#!/usr/bin/env python3
"""Produce consistent orthographic PNG previews from the exported STL meshes."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zlib

from export_stl import ROOT

WIDTH, HEIGHT = 1200, 900
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def validate_png(path: Path, width=WIDTH, height=HEIGHT) -> None:
    """Reject truncated, corrupt, wrongly sized or incomplete PNG files."""
    with path.open("rb") as stream:
        if stream.read(8) != PNG_SIGNATURE:
            raise ValueError(f"{path}: invalid PNG signature")
        first = True
        has_data = False
        while True:
            header = stream.read(8)
            if len(header) != 8:
                raise ValueError(f"{path}: incomplete PNG")
            size, kind = struct.unpack(">I4s", header)
            if size > path.stat().st_size - stream.tell() - 4:
                raise ValueError(f"{path}: truncated PNG chunk")
            data = stream.read(size)
            crc = stream.read(4)
            if len(crc) != 4 or struct.unpack(">I", crc)[0] != zlib.crc32(kind + data):
                raise ValueError(f"{path}: invalid PNG checksum")
            if first:
                if kind != b"IHDR" or size != 13 or struct.unpack_from(">II", data) != (width, height):
                    raise ValueError(f"{path}: unexpected PNG dimensions or header")
                first = False
            if kind == b"IDAT" and size > 0:
                has_data = True
            if kind == b"IEND":
                if size != 0 or not has_data or stream.read(1):
                    raise ValueError(f"{path}: invalid PNG end or missing image data")
                return


def generate_previews() -> int:
    sources = sorted((ROOT / "designs").rglob("*.scad"))
    for source in sources:
        relative = source.relative_to(ROOT / "designs")
        stl = ROOT / "build" / "stl" / relative.with_suffix(".stl")
        target = ROOT / "build" / "previews" / relative.with_suffix(".png")
        target.parent.mkdir(parents=True, exist_ok=True)

        # Render the actual exported geometry, not a separate SCAD revision.
        # Fixed relative names also avoid quoting arbitrary paths in SCAD.
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            directory = Path(temp)
            shutil.copyfile(stl, directory / "model.stl")
            wrapper = directory / "preview.scad"
            wrapper.write_text('import("model.stl", convexity=10);\n', encoding="utf-8")
            staging = directory / "preview.png"
            subprocess.run(
                ["openscad", "--hardwarnings", "--render", "--projection=o",
                 "--camera=0,0,0,55,0,25,100", "--autocenter", "--viewall",
                 f"--imgsize={WIDTH},{HEIGHT}", "--colorscheme=Tomorrow",
                 "-o", str(staging), str(wrapper)],
                cwd=directory, check=True, timeout=300,
            )
            validate_png(staging)
            staging.replace(target)
        print(f"Preview: {target.relative_to(ROOT)} ({WIDTH} x {HEIGHT}; {target.stat().st_size} bytes)", flush=True)
    return len(sources)


if __name__ == "__main__":
    count = generate_previews()
    summary = f"Generated {count} orthographic {WIDTH} × {HEIGHT} PNG preview(s)."
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(f"\n## 3D previews\n\n{summary}\n\nDownload the model-previews artifact to view the images.\n")
