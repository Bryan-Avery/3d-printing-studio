# Design and printing guide

## Model organisation

- Use descriptive, lower-case, hyphenated filenames (for example, `cable-clip.scad`).
- Create a subdirectory for each model as it grows. Keep its source, measurements and design notes together.
- Use millimetres, put adjustable dimensions near the top of OpenSCAD files and document assumptions.
- Keep reusable modules under `libraries/`. Every `.scad` file under `designs/` is treated as a standalone printable entry point by CI.
- Mirror the model's category under `exports/stl/` and `exports/3mf/` when saving exports.

## Exporting a model

In OpenSCAD, render the model before choosing File > Export > Export as STL. Alternatively, from a terminal with OpenSCAD on the PATH:

```sh
openscad -o exports/stl/model.stl designs/household/model.scad
```

Replace the illustrative paths with the actual model and output names.

## Automated export

Push design or library changes to `main` or open a pull request. The Generate STL files GitHub Actions workflow exports every design to a binary STL, preserving its relative directory. Download the `stl-models` artifact from the successful workflow run, unzip it and open the requested model in Bambu Studio. Artifacts are retained for 30 days; no STL binary is pushed back to the repository automatically.

For a local batch build, run `python3 scripts/export_stl.py` from the repository root with OpenSCAD installed and available on the PATH. On headless Linux use `xvfb-run -a python3 scripts/export_stl.py`. The exporter writes to `build/stl/`. Delete obsolete local output if a source was renamed or removed. Then run `python3 scripts/validate_models.py` to check mesh topology and dimensions (report: `build/validation/report.json`). The CI job publishes a separate `model-validation` artifact and blocks STL publication when required checks fail. Open boundaries, non-manifold topology, duplicate or degenerate triangles, inconsistent winding and non-positive signed volume are errors. Dimensions exceeding 256 mm along any model axis are warnings, not automatic rejection. Exact exported coordinates are used; the checks do not certify absence of self-intersections, correct shell nesting, mechanical suitability or printability.

## 3D preview images

After a successful export and mesh validation, the workflow renders a PNG of each STL and publishes the `model-previews` artifact. Download the ZIP from the same Actions run as the STL files. Previews are generated at 1200 × 900 pixels using a fixed camera rotation and automatic framing for each model.

For a local preview run after exporting and validating models, use `python3 scripts/generate_previews.py`. On headless Linux run it inside Xvfb with working software OpenGL. Preview images are saved in `build/previews/`, not committed to the repository. A preview is a geometric visual reference, not a sliced simulation of the print.

## Downloadable releases

For versioned downloads, use the repository's Releases tab. Download the STL ZIP, extract it, then import the chosen model into Bambu Studio. PNG previews and validation reports are separate assets. SHA-256 checksums are included for download integrity.

To publish a new version, update `VERSION` on `main`. Releases are created only after model exports, validation and previews succeed. Published versions are not automatically replaced. A failed release can be retried on its original push workflow; if a draft already exists, review it before retrying rather than automatically overwriting it.

## Blender multicolour assemblies

For a Blender design, put the procedural Python builder, a `blender-model.json` manifest and a README together below `designs/`. Use Blender 4.3.2 and output to the `WAVE_OUT` environment directory. Run `python3 scripts/build_blender_models.py` from a clean repository with Blender installed. The workflow builds, validates and publishes matching colour STLs, a standard 3MF assembly, Blender source and actual colour previews.

Import the 3MF, or select all matching colour STLs together when importing into Bambu Studio and choose to load as a single multipart object. Assign materials/AMS slots, then save a printer-specific 3MF project after checking the settings and sliced preview. Do not import the components separately and re-centre each one.

## Bambu Lab A1

- Nominal build volume: 256 × 256 × 256 mm.
- Select the actual printer, installed nozzle and build plate in Bambu Studio.
- PLA is a useful starting material for simple prototypes; select appropriate materials for the final use.
- Check orientation, clearances, supports, first-layer contact and the sliced preview.
- Print a small fit-test for parts that need accurate dimensions.
- Record the material, nozzle, layer height, wall count, infill, orientation and any fit issues alongside the design.

STL contains geometry but not a complete printer setup. Save a 3MF project from Bambu Studio when you need to retain slicing settings. Verify settings again before printing on a different machine.

Do not publish private information, third-party models without permission, or printer credentials in this public repository.


## Articulated models

Keep the supplied print layout aligned. Read each model's joint clearance and assembly notes, inspect the sliced layers to make sure moving gaps are open, and prevent support material from fusing pins or sockets. Test on the real printer before distributing. Models with removable parts are decorative prototypes, not certified toys.
