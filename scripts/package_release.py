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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    version = read_version(ROOT / "VERSION")
    for asset in package(args.input, args.output, version, ROOT / "LICENSE"):
        print(f"Packaged {asset.name}")


if __name__ == "__main__":
    main()
