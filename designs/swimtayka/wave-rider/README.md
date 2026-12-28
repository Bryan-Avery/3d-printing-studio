# Tayka the Wave Rider

Original SwimTayka decorative mascot, first prototype, designed for a Bambu Lab A1 Combo (three PETG colours). Roughly 90 mm long × 52 mm wide × 66 mm high. The cap, goggle surrounds, beak and body wave motifs use lime; body, wings, pupils and lettering use navy; cheek/lens details use grey.

## Download and print
Use the `multicolour-models` Actions artifact or the versioned release ZIP. The folder contains an editable Blender file, a standard 3MF assembly, aligned binary STL colour regions, an actual rendered preview and a validation report. Open the 3MF in Bambu Studio, or import all three STLs simultaneously as one multipart object. Map colours to actual AMS slots and verify the slicer preview. The 3MF contains model geometry/materials, not Bambu-specific slicing settings or G-code.

Use the installed 0.4 mm nozzle, correct build plate and the respective PETG Basic/Matte profiles. As a starting point try 0.16 mm layers, 3 walls and 15% infill; review supports under the beak, wings and tail. Grey refill needs a compatible reusable spool. Do not mix PLA and PETG for this model.

## Source
`build_wave_rider.py` creates the three non-overlapping aligned colour volumes using Blender, exports the combined 3MF and editable .blend, and renders the actual geometry. `blender-model.json` declares generated files and print colours. The pipeline regenerates binaries instead of committing them.

Local build (Blender 4.3.2): `python3 scripts/build_blender_models.py` from the repository root. Output: `build/multicolour/swimtayka/wave-rider/`.

The actual mesh is a simplified interpretation of the original concept. Mesh and assembly checks are not physical print tests, guarantees of slicer compatibility, or toy safety certification. Use as a decorative collectible, not a flotation aid or children's bath toy.
