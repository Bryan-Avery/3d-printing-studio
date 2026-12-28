#!/usr/bin/env python3
"""Discover procedural Blender builds; validate and publish aligned colour assemblies."""
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from export_stl import ROOT
from validate_models import inspect_mesh
from generate_previews import validate_png

NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}


def safe_relative(name):
    p = Path(name)
    if not name or p.is_absolute() or ".." in p.parts or "\\" in name:
        raise ValueError(f"Unsafe manifest path: {name}")
    return p


def model_files(manifest):
    if manifest["schema"] != 1 or not manifest["parts"]:
        raise ValueError("Unsupported or empty Blender model manifest")
    if len({p["name"] for p in manifest["parts"]}) != len(manifest["parts"]):
        raise ValueError("Duplicate colour names")
    result = [safe_relative(manifest[k]) for k in ("assembly", "source", "preview")]
    result.extend(safe_relative(p["file"]) for p in manifest["parts"])
    if manifest.get("motion_report"):
        result.append(safe_relative(manifest["motion_report"]))
    if manifest.get("layout_preview"):
        result.append(safe_relative(manifest["layout_preview"]))
    if len(set(result)) != len(result):
        raise ValueError("Duplicate artifact paths")
    return result


def check_3mf(path, parts, results):
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("Corrupt 3MF ZIP")
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    if root.attrib.get("unit") != "millimeter":
        raise ValueError("3MF must declare millimetres")
    objects = root.findall("m:resources/m:object", NS)
    meshes = [o for o in objects if o.find("m:mesh", NS) is not None]
    by_name = {o.attrib.get("name", "").lower(): o for o in meshes}
    if len(meshes) != len(parts) or set(by_name) != {p["name"].lower() for p in parts}:
        raise ValueError("3MF colour objects do not match manifest")
    for part in parts:
        o = by_name[part["name"].lower()]
        tris = o.findall("m:mesh/m:triangles/m:triangle", NS)
        vertices = o.findall("m:mesh/m:vertices/m:vertex", NS)
        if len(tris) != results[part["file"]]["triangles"] or not vertices:
            raise ValueError("3MF and STL geometry counts differ")
        for t in tris:
            if any(not 0 <= int(t.attrib[k]) < len(vertices) for k in ("v1", "v2", "v3")):
                raise ValueError("3MF triangle index out of range")
    items = root.findall("m:build/m:item", NS)
    if len(items) != 1:
        raise ValueError("Expected one assembled build item")
    assembly = next((o for o in objects if o.attrib["id"] == items[0].attrib["objectid"]), None)
    if assembly is None or items[0].attrib.get("transform"):
        raise ValueError("Invalid or transformed 3MF build item")
    components = assembly.findall("m:components/m:component", NS)
    if (len(components) != len(meshes)
        or {c.attrib["objectid"] for c in components} != {o.attrib["id"] for o in meshes}
        or any(c.attrib.get("transform") for c in components)):
        raise ValueError("3MF must contain all aligned meshes as one assembly")


def check_connected(paths, expected=1):
    """Check exact exported vertex contact across all colour surfaces."""
    parents = []
    index = {}
    bounds = [[float("inf")] * 3, [float("-inf")] * 3]

    def find(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    def idx(vertex):
        if vertex not in index:
            index[vertex] = len(parents)
            parents.append(len(parents))
            for axis, x in enumerate(vertex):
                bounds[0][axis] = min(bounds[0][axis], x)
                bounds[1][axis] = max(bounds[1][axis], x)
        return index[vertex]

    for path in paths:
        with path.open("rb") as f:
            header = f.read(84)
            count, = struct.unpack_from("<I", header, 80)
            for _ in range(count):
                data = struct.unpack("<12fH", f.read(50))
                a, b, c = [idx(tuple(data[i:i+3])) for i in (3, 6, 9)]
                parents[find(b)] = find(a)
                parents[find(c)] = find(a)
    components = len({find(i) for i in range(len(parents))})
    dimensions = [b-a for a,b in zip(*bounds)]
    if components != expected:
        raise ValueError(f"Expected {expected} exact-contact physical components, found {components}")
    return {"surface_components": components, "dimensions_mm": dimensions,
            "contact_method": "Exact shared STL vertices; not a slicer or physical print guarantee"}


def source_files(manifest):
    return [safe_relative(name) for name in manifest.get("source_files", [])]


def validate_motion(directory, manifest):
    """Require the authored joint-count, clearances and zero sampled collisions."""
    if not manifest.get("motion_report"):
        return None
    data = json.loads((directory / safe_relative(manifest["motion_report"])).read_text())
    count = manifest["joint_count"]
    if (data["status"] != "passed" or data["joint_count"] != count
        or len(data["body_joints"]) != count
        or {joint["joint"] for joint in data["body_joints"]} != set(range(1, count+1))):
        raise ValueError("Motion report has the wrong joint count or status")
    def clearance(value, threshold):
        return isinstance(value, (int, float)) and math.isfinite(value) and value >= threshold
    def samples(values, expected_angles, angle_key):
        if ({row[angle_key] for row in values} != set(expected_angles)
            or len(values) != len(expected_angles)
            or any(row["triangle_intersections"] != 0 for row in values)):
            raise ValueError("Motion check is missing a required position or found a collision")
    sweep = manifest["joint_sweep_degrees"]
    for joint in data["body_joints"]:
        if not (clearance(joint["radial_clearance_mm"], .4)
                and clearance(joint["axial_clearance_mm"], .5)
                and clearance(joint["retention_margin_mm"], .5)):
            raise ValueError("Joint clearance or retention margin is too small")
        samples(joint["simulated_positions"], [-sweep,-sweep/2,0,sweep/2,sweep], "angle_deg")
    samples(data["whole_chain_poses"], [-sweep,0,sweep], "angle_per_joint_deg")
    bases = data["print_layout_base_z_mm"]
    if (data["print_layout_intersections"] != 0
        or len(bases) != manifest["expected_surface_components"]
        or any(not math.isfinite(z) or abs(z) > .01 for z in bases.values())):
        raise ValueError("Print layout has intersections or misplaced components")
    if not clearance(data["plug_clearance_mm"], .3):
        raise ValueError("Removable pivot clearance is too small")
    plugs = data["removable_pivot_checks"]
    if len(plugs)!=3 or {p["part"] for p in plugs} != {"head","wing-left","wing-right"}:
        raise ValueError("Missing removable pivot checks")
    for plug in plugs:
        samples(plug["simulated_positions"], [-15,-8,0,8,15], "angle_deg")
    dimensions = data["assembled_dimensions_mm"]
    if len(dimensions)!=3 or not all(clearance(x, 1) for x in dimensions):
        raise ValueError("Invalid assembled dimensions")
    if abs(dimensions[1]-manifest["target_length_mm"]) > manifest.get("length_tolerance_mm", .15):
        raise ValueError("Articulated assembled length differs from manifest")
    return data


def validate_package(directory, manifest):
    for rel in model_files(manifest):
        if not (directory / rel).is_file() or (directory / rel).stat().st_size == 0:
            raise ValueError(f"Missing generated artifact: {rel}")
    with (directory / safe_relative(manifest["source"])).open("rb") as f:
        if f.read(7) != b"BLENDER":
            raise ValueError("Expected uncompressed Blender project")
    results = {}
    for part in manifest["parts"]:
        result = inspect_mesh(directory / safe_relative(part["file"]))
        results[part["file"]] = result
        if result["status"] == "failed":
            raise ValueError(f"{part['file']}: {result['errors']}")
    check_3mf(directory / safe_relative(manifest["assembly"]), manifest["parts"], results)
    validate_png(directory / safe_relative(manifest["preview"]), *manifest["preview_dimensions"])
    if manifest.get("layout_preview"):
        validate_png(directory / safe_relative(manifest["layout_preview"]), *manifest["preview_dimensions"])
    expected = manifest.get("expected_surface_components", 1)
    assembly = check_connected([directory / safe_relative(p["file"]) for p in manifest["parts"]], expected)
    motion = validate_motion(directory, manifest)
    if motion is None and abs(max(assembly["dimensions_mm"])-manifest["target_length_mm"]) > .15:
        raise ValueError("Assembly size does not match manifest")
    warnings = [warning for result in results.values() for warning in result["warnings"]]
    if any(x > 256 for x in assembly["dimensions_mm"]):
        if motion is not None:
            raise ValueError("Articulated print layout exceeds A1 nominal build volume")
        warnings.append("Assembly exceeds A1 nominal build volume; check orientation in slicer")
    return {"status": "warning" if warnings else "passed", "model": manifest["name"],
            "parts": results, "assembly": assembly, "motion": motion, "warnings": warnings,
            "scope": "Mesh topology, exact vertex contact and 3MF component structure. Not overlap, slicing, mechanical or toy-safety certification."}


def build_all():
    manifests = sorted((ROOT / "designs").rglob("blender-model.json"))
    for manifest_path in manifests:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        model_files(manifest)
        relative = manifest_path.parent.relative_to(ROOT / "designs")
        target = ROOT / "build" / "multicolour" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise ValueError(f"Output already exists; use a clean build: {target}")
        print(f"Building Blender model {relative}", flush=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            directory = Path(tmp)
            builder = manifest_path.parent / safe_relative(manifest["builder"])
            env = dict(os.environ, WAVE_OUT=str(directory))
            subprocess.run([os.environ.get("BLENDER", "blender"), "--background", "--factory-startup",
                            "-t", "4", "--python-exit-code", "1", "--python", str(builder)],
                           check=True, env=env, timeout=900, cwd=manifest_path.parent)
            report = validate_package(directory, manifest)
            target.mkdir()
            for file in model_files(manifest):
                dest = target / file
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(directory / file, dest)
            for file in [Path("blender-model.json"), Path("README.md")] + source_files(manifest):
                dest = target / file
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(manifest_path.parent / file, dest)
            (target / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
            print(f"{relative}: {report['status']} | {report['assembly']}", flush=True)
    return len(manifests)


if __name__ == "__main__":
    count = build_all()
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"count={count}\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(f"\n## Blender multicolour models\n\n{count} model(s) validated. Download the multicolour-models artifact for aligned STLs, 3MF, Blender source, previews and model reports.\n")

