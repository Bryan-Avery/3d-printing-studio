# Design and printing guide

## Model organisation

- Use descriptive, lower-case, hyphenated filenames (for example, `cable-clip.scad`).
- Create a subdirectory for each model as it grows. Keep its source, measurements and design notes together.
- Use millimetres, put adjustable dimensions near the top of OpenSCAD files and document assumptions.
- Keep reusable modules under `libraries/`.
- Mirror the model's category under `exports/stl/` and `exports/3mf/` when saving exports.

## Exporting a model

In OpenSCAD, render the model before choosing File > Export > Export as STL. Alternatively, from a terminal with OpenSCAD on the PATH:

```sh
openscad -o exports/stl/model.stl designs/household/model.scad
```

Replace the illustrative paths with the actual model and output names.

## Bambu Lab A1

- Nominal build volume: 256 × 256 × 256 mm.
- Select the actual printer, installed nozzle and build plate in Bambu Studio.
- PLA is a useful starting material for simple prototypes; select appropriate materials for the final use.
- Check orientation, clearances, supports, first-layer contact and the sliced preview.
- Print a small fit-test for parts that need accurate dimensions.
- Record the material, nozzle, layer height, wall count, infill, orientation and any fit issues alongside the design.

STL contains geometry but not a complete printer setup. Save a 3MF project from Bambu Studio when you need to retain slicing settings. Verify settings again before printing on a different machine.

Do not publish private information, third-party models without permission, or printer credentials in this public repository.
