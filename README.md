# 3D Printing Studio

A collection of parametric 3D models, OpenSCAD designs and print-ready files for Bambu Lab 3D printers, starting with the A1.

## Repository structure

| Directory | Purpose |
| --- | --- |
| `designs/calibration/` | Test prints and dimensional calibration models |
| `designs/household/` | Everyday objects and household parts |
| `designs/swimtayka/` | SwimTayka medals, keyrings and other original designs |
| `designs/automotive/` | Non-safety-critical vehicle accessories |
| `designs/electronics/` | Enclosures, mounts and cable organisers |
| `designs/personalised/` | Name tags, gifts and customised models |
| `libraries/` | Reusable OpenSCAD modules |
| `exports/stl/` | Exported geometry ready for slicing |
| `exports/3mf/` | Saved Bambu Studio projects and 3MF models |
| `print-profiles/` | Printer and material settings |
| `documentation/` | Instructions and design notes |
| `scripts/` | Automated export and validation scripts |
| `.github/workflows/` | STL build and validation workflows |

## Getting started

1. Install [OpenSCAD](https://openscad.org/) and [Bambu Studio](https://bambulab.com/en/download/studio).
2. Create or open a model under `designs/`.
3. Adjust its dimensions in millimetres and render it in OpenSCAD (F6).
4. Export it as STL, then import it into Bambu Studio.
5. Select your A1, nozzle, build plate and filament. Slice, preview all layers, and check the model's dimensions and supports before printing.
6. Save the source design and, if helpful, the STL and 3MF project in the corresponding directories.

See [Design and printing guide](documentation/printing-guide.md) for conventions.

## Automation

The **Generate STL files** workflow runs when models, shared libraries or the exporter change on the main branch, on relevant pull requests, or when manually dispatched from the [Actions tab](https://github.com/Bryan-Avery/3d-printing-studio/actions).

It checks out the source on a GitHub-hosted Ubuntu runner, renders each `.scad` design with OpenSCAD, checks the binary STL files and validates the mesh topology. The `stl-models` ZIP artifact is retained for 30 days. Open a successful run and download it from **Artifacts**. Paths inside the artifact mirror the model categories.

A 20 mm calibration cube is included as a first working example. Keep shared modules under `libraries/`; every `.scad` file in `designs/` must render a standalone 3D model.

To render locally with OpenSCAD installed:

```sh
python3 scripts/export_stl.py
```

Output is saved under `build/stl/`, not committed back into Git. Run `python3 scripts/validate_models.py` after exporting locally. The CI job fails on malformed or empty STL files, degenerate and duplicate triangles, open or non-manifold edges and vertices, inconsistent winding, or non-positive enclosed signed volume. Axis-aligned dimensions exceeding the A1's nominal 256 × 256 × 256 mm build volume generate warnings rather than blocking exports, because reorientation, scaling or splitting may help.

Download the `model-validation` artifact for per-model triangle counts, dimensions, signed volume, errors and warnings. The report is uploaded when mesh validation completes, even when it finds errors; malformed files or render failures may instead fail at the earlier export step. Invalid mesh builds do not publish STL artifacts.

Validation uses exact exported vertex coordinates; it does not repair models or fully detect self-intersections, inter-shell orientation problems, mechanical suitability or printability. Always preview in Bambu Studio before printing.

### 3D previews

Every successful model validation run with at least one model also renders a 1200 × 900 PNG at a consistent oblique, orthographic viewing angle. The renderer imports the validated STL mesh, rather than rerendering the original OpenSCAD source. The `model-previews` artifact mirrors the STL directory structure and is retained for 30 days. STL files and validation reports are uploaded separately before preview generation.

To generate previews locally after export and validation:

```sh
python3 scripts/generate_previews.py
```

On headless Linux, use `xvfb-run -a -s "-screen 0 1280x1024x24" python3 scripts/generate_previews.py` with OpenSCAD, Xvfb and software OpenGL installed. The images are written to `build/previews/`. They show the exported geometry, not the colour, layer paths, supports or finish of a physical print.

## Download releases

Get versioned, non-expiring model downloads from the [GitHub Releases page](https://github.com/Bryan-Avery/3d-printing-studio/releases). Each release includes STL and PNG ZIP files, the validation JSON report and SHA-256 checksums. GitHub also provides the tagged source archives.

The `VERSION` file contains the intended release version (major.minor.patch). To publish a new release, update it in a commit on `main` (for example, `0.1.0` to `0.2.0`). After export, validation and previews succeed, the workflow publishes that version and tags the exact commit. Subsequent builds of the same published version skip release creation; existing releases are not overwritten. Pull requests and manual dispatches only build artifacts, never publish releases. Use a version bump on `main` for a new public release. Use the Actions tab for intermediate builds.

## Multicolour Blender models

[Tayka the Wave Rider](designs/swimtayka/wave-rider/) is the first Blender-based multicolour mascot, designed for the A1 Combo. A `blender-model.json` manifest specifies the procedural builder and generated assembly, aligned colour region STLs, editable Blender file and preview.

The workflow installs a checksum-verified Blender 4.3.2 release only when Blender manifests exist, runs the builder headlessly, validates each colour mesh, verifies one connected colour assembly, checks 3MF components and the generated PNG, and publishes the full `multicolour-models` artifact. Versioned releases additionally contain a multicolour ZIP and direct model 3MF downloads. Normal OpenSCAD builds continue unchanged.

Binaries are generated, not committed. The 3MF assembly does not encode Bambu Studio printer settings; use the actual printer, material profiles and AMS slot assignments when slicing. The colour geometry checks do not replace physical print testing.

## Licence

The existing [MIT licence](LICENSE) applies to the repository's original files. Only contribute designs and assets that you have the right to share. Check the suitability of each model for its intended use before printing or relying on it.


### Tayka Flex (articulated)

[Tayka Flex](designs/swimtayka/tayka-flex/) adds a parabolic five-section articulated duck with four captive body hinges and removable rotating head/wings. The multicolour pipeline now supports a declared number of physical components and validates sampled joint motion before packaging. The 3MF is a print layout rather than the assembled preview pose; preserve the aligned colour meshes.

**v0.4.0:** Tayka Flex now has a smoother continuous shell outline, narrower exterior joint gaps, curved stripes, nested head and swept wings. Its predecessor remains available in release v0.3.0.

## Saved print projects

- [SwimTayka Open Water Tag](exports/3mf/swimtayka/open-water-tag/) — single-colour keyring with cut-out logo and swimmer motif; original 3MF, preview and extracted STL.
- [SwimTayka FROGS Challenge Winner 2027](exports/3mf/swimtayka/frogs-challenge-winner-2027/) - four-colour frog trophy, original 3MF, preview and AMS Lite setup.
- [Bambu A1 filament inventory](print-profiles/bambu-a1-filament-inventory.md) - available PLA Basic and PLA Matte colours.
