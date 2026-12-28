#!/usr/bin/env python3
"""Check exported STL mesh topology and report A1 size guidance."""
from collections import defaultdict
import json
import math
import os
from pathlib import Path
import struct

from export_stl import ROOT, validate_stl

BUILD_VOLUME_MM = (256.0, 256.0, 256.0)


def subtract(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def connected_fan(pairs):
    """A vertex link must be a single connected fan for a closed surface."""
    graph = defaultdict(set)
    for a, b in pairs:
        graph[a].add(b)
        graph[b].add(a)
    seen = set()
    stack = [next(iter(graph))]
    while stack:
        v = stack.pop()
        if v not in seen:
            seen.add(v)
            stack.extend(graph[v] - seen)
    return len(seen) == len(graph)


def inspect_mesh(path: Path) -> dict:
    triangles = validate_stl(path)
    vertices = []
    index = {}
    edges = defaultdict(lambda: [0, 0])
    links = defaultdict(list)
    faces = set()
    volumes = []
    degenerate = duplicates = 0
    origin = None

    with path.open("rb") as stream:
        stream.seek(84)
        for _ in range(triangles):
            data = struct.unpack("<12fH", stream.read(50))
            points = [tuple(data[i:i + 3]) for i in (3, 6, 9)]
            if origin is None:
                origin = points[0]
            ids = []
            for point in points:
                if point not in index:
                    index[point] = len(vertices)
                    vertices.append(point)
                ids.append(index[point])
            a, b, c = points
            if len(set(ids)) != 3 or cross(subtract(b, a), subtract(c, a)) == (0, 0, 0):
                degenerate += 1
                continue
            face = tuple(sorted(ids))
            if face in faces:
                duplicates += 1
            faces.add(face)
            a, b, c = ids
            for u, v in ((a, b), (b, c), (c, a)):
                record = edges[tuple(sorted((u, v)))]
                record[0] += 1
                record[1] += 1 if u < v else -1
            for v, p, q in ((a, b, c), (b, c, a), (c, a, b)):
                links[v].append((p, q))
            a, b, c = (subtract(point, origin) for point in points)
            volumes.append(dot(a, cross(b, c)) / 6.0)

    open_edges = sum(count == 1 for count, balance in edges.values())
    nonmanifold_edges = sum(count > 2 for count, balance in edges.values())
    inconsistent_edges = sum(count == 2 and balance != 0 for count, balance in edges.values())
    nonmanifold_vertices = 0
    # Check links only when edge incidence is valid, avoiding misleading
    # secondary errors for already open or branched edges.
    if not (open_edges or nonmanifold_edges or degenerate or duplicates):
        nonmanifold_vertices = sum(not connected_fan(pairs) for pairs in links.values())

    dimensions = [max(v[i] for v in vertices) - min(v[i] for v in vertices)
                  for i in range(3)]
    volume = math.fsum(volumes)
    errors = []
    warnings = []
    for count, label in (
        (degenerate, "degenerate triangles"),
        (duplicates, "duplicate triangles"),
        (open_edges, "open boundary edges"),
        (nonmanifold_edges, "non-manifold edges"),
        (inconsistent_edges, "inconsistent winding edges"),
        (nonmanifold_vertices, "non-manifold vertices"),
    ):
        if count:
            errors.append(f"{count} {label}")
    if not errors and volume <= 0:
        errors.append("Non-positive signed volume; check orientation or enclosed volume.")
    if any(size > limit for size, limit in zip(dimensions, BUILD_VOLUME_MM)):
        warnings.append("Axis-aligned dimensions exceed the A1 nominal build volume; reorient, scale or split the model and check in Bambu Studio.")

    return {
        "status": "failed" if errors else ("warning" if warnings else "passed"),
        "triangles": triangles,
        "vertices": len(vertices),
        "dimensions_mm": dimensions,
        "signed_volume_mm3": volume,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    sources = sorted((ROOT / "designs").rglob("*.scad"))
    report_dir = ROOT / "build" / "validation"
    report_dir.mkdir(parents=True, exist_ok=True)
    models = []
    for source in sources:
        relative = source.relative_to(ROOT / "designs").with_suffix(".stl")
        try:
            result = inspect_mesh(ROOT / "build" / "stl" / relative)
        except (ValueError, OSError, struct.error) as exc:
            result = {"status": "failed", "errors": [str(exc)], "warnings": []}
        result["model"] = relative.as_posix()
        models.append(result)
        print(f"{relative}: {result['status']}")
        for message in result["errors"] + result["warnings"]:
            print(f"  {message}")

    counts = {status: sum(model["status"] == status for model in models)
              for status in ("passed", "warning", "failed")}
    report = {
        "schema_version": 1,
        "build_volume_mm": BUILD_VOLUME_MM,
        "validation_scope": "Exact-coordinate mesh topology, winding, signed volume, dimensions. Self-intersections, mechanical strength, slicer feasibility and inter-shell orientation are not fully assessed.",
        "counts": counts,
        "models": models,
    }
    (report_dir / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    summary = (f"Mesh checks: {counts['passed']} passed, "
               f"{counts['warning']} with warnings, {counts['failed']} failed.")
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(f"\n## Mesh validation\n\n{summary}\n\nDownload the model-validation artifact for per-model dimensions, triangle counts, errors and warnings.\n")
    return int(counts["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
