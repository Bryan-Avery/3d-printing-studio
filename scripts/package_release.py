#!/usr/bin/env python3
"""Package matching STL, preview and validation artifacts for a versioned release."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def read_version(path):
    version = Path(path).read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("VERSION must be a semantic version, for example 0.1.0")
    return version


def relative_files(directory, extension):
    return {p.relative_to(directory).as_posix(): p
            for p in sorted(directory.rglob(f"*{extension}")) if p.is_file()}


def make_zip(destination, files, licence):
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, path in sorted(files.items()):
            archive.write(path, arcname=name)
        archive.write(licence, arcname="LICENSE")


def package(artifact_dir, output_dir, version, licence):
    stls = relative_files(artifact_dir / "stl-models", ".stl")
    previews = relative_files(artifact_dir / "model-previews", ".png")
    report_path = artifact_dir / "model-validation" / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    models = report["models"]
    if not stls or not models or report["counts"]["failed"] or any(
        m["status"] not in ("passed", "warning") or m["errors"] for m in models
    ):
        raise ValueError("Release requires at least one successfully validated model")
    reported = {m["model"] for m in models}
    expected_pngs = {Path(name).with_suffix(".png").as_posix() for name in stls}
    if len(models) != len(reported) or set(stls) != reported or set(previews) != expected_pngs:
        raise ValueError("STL, preview and validation artifacts do not match")

    output_dir.mkdir(parents=True, exist_ok=True)
    tag = f"v{version}"
    stl_zip = output_dir / f"stl-models-{tag}.zip"
    preview_zip = output_dir / f"model-previews-{tag}.zip"
    report_file = output_dir / f"model-validation-{tag}.json"
    make_zip(stl_zip, stls, licence)
    make_zip(preview_zip, previews, licence)
    shutil.copyfile(report_path, report_file)
    assets = (stl_zip, preview_zip, report_file)
    with (output_dir / "SHA256SUMS.txt").open("w", encoding="utf-8") as stream:
        for asset in assets:
            digest = hashlib.sha256()
            with asset.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
            stream.write(f"{digest.hexdigest()}  {asset.name}\n")

    warning_count = sum(m["status"] == "warning" for m in models)
    (output_dir / "release-notes.md").write_text(
        f"# 3D Printing Studio {tag}\n\n"
        f"Generated from the release commit: {len(stls)} model(s), "
        f"{warning_count} with validation warnings.\n\n"
        "## Downloads\n\n"
        "- **STL models:** unzip and import the desired model into Bambu Studio.\n"
        "- **Model previews:** PNG images of the exported geometry.\n"
        "- **Validation report:** model dimensions, mesh checks and warnings.\n"
        "- **SHA256SUMS.txt:** SHA-256 integrity checksums of the three downloads.\n\n"
        "Review the report and slice the model for your own printer, nozzle and "
        "material before printing. Geometry checks cannot guarantee printability "
        "or mechanical safety. Original models are released under the MIT licence.\n",
        encoding="utf-8")
    return assets


def package_all(artifact_dir, output_dir, version, licence):
    """Support legacy single-colour releases and optional multicolour packages."""
    assets = []
    stls = relative_files(artifact_dir / "stl-models", ".stl")
    if stls:
        assets.extend(package(artifact_dir, output_dir, version, licence))
        notes = (output_dir / "release-notes.md").read_text(encoding="utf-8")
    else:
        if relative_files(artifact_dir / "model-previews", ".png"):
            raise ValueError("Single-colour previews have no STL files")
        report_file = artifact_dir / "model-validation" / "report.json"
        if report_file.exists() and json.loads(report_file.read_text())["models"]:
            raise ValueError("Single-colour validation report has no STL files")
        output_dir.mkdir(parents=True, exist_ok=True)
        notes = f"# 3D Printing Studio v{version}\n\n"

    multi = artifact_dir / "multicolour-models"
    manifests = sorted(multi.rglob("blender-model.json"))
    if multi.exists() and not manifests:
        raise ValueError("Multicolour artifact has no model manifests")
    if manifests:
        from build_blender_models import model_files, source_files, validate_motion, safe_relative
        members = {}
        for mf in manifests:
            directory = mf.parent
            manifest = json.loads(mf.read_text())
            required = model_files(manifest)
            report = json.loads((directory / "validation.json").read_text())
            expected_parts = {p["file"] for p in manifest["parts"]}
            if (report["status"] not in ("passed", "warning")
                or report["assembly"]["surface_components"] != manifest.get("expected_surface_components", 1)
                or set(report["parts"]) != expected_parts
                or any(r["status"] not in ("passed", "warning") or r["errors"] for r in report["parts"].values())):
                raise ValueError(f"Unvalidated multicolour model {mf}")
            if manifest.get("motion_report") and validate_motion(directory, manifest) != report.get("motion"):
                raise ValueError(f"Motion validation report does not match {mf}")
            for rel in required + source_files(manifest) + [Path("blender-model.json"), Path("README.md"), Path("validation.json")]:
                path = directory / rel
                if not path.is_file() or not path.stat().st_size:
                    raise ValueError(f"Missing release file {path}")
                members[path.relative_to(multi).as_posix()] = path
            slug = "-".join(directory.relative_to(multi).parts)
            if not re.fullmatch(r"[a-z0-9-]+", slug):
                raise ValueError("Use lower-case hyphenated Blender design directories")
            direct = output_dir / f"{slug}-v{version}.3mf"
            if direct.exists():
                raise ValueError("Duplicate release model name")
            shutil.copyfile(directory / manifest["assembly"], direct)
            assets.append(direct)
            if manifest.get("publish_preview"):
                preview = output_dir / f"{slug}-v{version}.png"
                if preview.exists():
                    raise ValueError("Duplicate release preview name")
                shutil.copyfile(directory / safe_relative(manifest["preview"]), preview)
                assets.append(preview)
        archive = output_dir / f"multicolour-models-v{version}.zip"
        make_zip(archive, members, licence)
        assets.append(archive)
        notes += f"\n## Multicolour Blender models ({len(manifests)})\n\n"
        notes += "The multicolour ZIP contains aligned colour STLs, 3MF assemblies, editable .blend files, actual renders and validation reports. Direct 3MF downloads are also provided. These are geometrical models, not sliced Bambu Studio print projects; verify AMS colours and supports. Articulated models include joint motion reports and parameter files. Keep the print layout intact and inspect joint gaps before printing.\n"
    if not assets:
        raise ValueError("Release contains no validated models")
    with (output_dir / "SHA256SUMS.txt").open("w", encoding="utf-8") as stream:
        for asset in assets:
            digest = hashlib.sha256()
            with asset.open("rb") as data:
                for block in iter(lambda: data.read(1024*1024), b""):
                    digest.update(block)
            stream.write(f"{digest.hexdigest()}  {asset.name}\n")
    notes = notes.replace("SHA-256 integrity checksums of the three downloads", "SHA-256 integrity checksums of all model downloads")
    if not stls:
        notes += "\nSHA256SUMS.txt lists integrity checksums for the downloads.\n"
    (output_dir / "release-notes.md").write_text(notes,encoding="utf-8")
    return assets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    version = read_version(ROOT / "VERSION")
    for asset in package_all(args.input, args.output, version, ROOT / "LICENSE"):
        print(f"Packaged {asset.name}")


if __name__ == "__main__":
    main()

