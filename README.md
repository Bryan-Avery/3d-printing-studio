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

It checks out the source on a GitHub-hosted Ubuntu runner, renders each `.scad` design with OpenSCAD and validates the generated binary STL files. The `stl-models` ZIP artifact is retained for 30 days. Open a successful run and download it from **Artifacts**. Paths inside the artifact mirror the model categories.

A 20 mm calibration cube is included as a first working example. Keep shared modules under `libraries/`; every `.scad` file in `designs/` must render a standalone 3D model.

To render locally with OpenSCAD installed:

```sh
python3 scripts/export_stl.py
```

Output is saved under `build/stl/`, not committed back into Git. The exporter checks structural integrity of binary STL files, not whether they are manifold, dimensionally accurate, or safe for their intended use. Always preview in Bambu Studio before printing.

## Licence

The existing [MIT licence](LICENSE) applies to the repository's original files. Only contribute designs and assets that you have the right to share. Check the suitability of each model for its intended use before printing or relying on it.
