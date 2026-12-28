#!/usr/bin/env python3
"""Render each OpenSCAD entry point under designs/ to a binary STL."""
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def validate_stl(path: Path) -> int:
    """Check the binary STL header, size, triangle count and finite coordinates."""
    with path.open("rb") as stream:
        header = stream.read(84)
        if len(header) != 84:
            raise ValueError(f"{path}: truncated STL header")
        count, = struct.unpack_from("<I", header, 80)
        if count == 0 or path.stat().st_size != 84 + 50 * count:
            raise ValueError(f"{path}: empty or malformed binary STL")
        for _ in range(count):
            triangle = stream.read(50)
            if len(triangle) != 50:
                raise ValueError(f"{path}: truncated STL triangle")
            values = struct.unpack("<12fH", triangle)
            if not all(math.isfinite(value) for value in values[:12]):
                raise ValueError(f"{path}: non-finite triangle values")
    return count


def export_models() -> int:
    sources = sorted((ROOT / "designs").rglob("*.scad"))
    output_root = ROOT / "build" / "stl"
    env = os.environ.copy()
    libraries = str(ROOT / "libraries")
    env["OPENSCADPATH"] = os.pathsep.join(
        item for item in (libraries, env.get("OPENSCADPATH")) if item
    )
    for source in sources:
        relative = source.relative_to(ROOT / "designs")
        target = output_root / relative.with_suffix(".stl")
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"Rendering {relative}", flush=True)
        # Do not publish a partially written or invalid file.
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            staging = Path(temp) / target.name
            subprocess.run(
                ["openscad", "--hardwarnings", "--export-format", "binstl",
                 "-o", str(staging), str(source)],
                check=True, timeout=300, cwd=source.parent, env=env
            )
            triangles = validate_stl(staging)
            staging.replace(target)
        print(f"  {target.relative_to(ROOT)} ({triangles} triangles)", flush=True)
    return len(sources)


if __name__ == "__main__":
    count = export_models()
    summary = f"Generated and checked {count} STL model(s)."
    print(summary)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            stream.write(f"count={count}\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(f"## STL export\n\n{summary}\n")
