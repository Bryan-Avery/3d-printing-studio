# Tayka Flex - Articulated Edition

An original SwimTayka decorative duck with a parabolic taper, five rigid linked body segments, four captive vertical print-in-place hinges and three removable rotating plug-on parts (swimming head and two wings). Uses Aaron's navy PETG Basic, lime PETG Matte and grey PETG Basic. Approximately 139 mm long assembled. Release 0.4.0 refines the model towards the reference concept: a continuous lofted body envelope, 4.3 mm neutral shell gaps, concealed hinge reliefs, recessed swivel neck, longer swept wings with grey pivot buttons, an upswept tapered tail and curved colour bands. The photograph-like concept remains an artistic target, not a dimensionally exact rendering.

## Build and downloads

Download the direct 3MF from the release or the multicolour ZIP containing aligned colour STLs, editable Blender print layout, actual assembled render, top-down print layout render, joint checks, construction Python and parameters. Open the 3MF in Bambu Studio; it places the body chain and removable head/wings on the same plate. Do NOT auto-arrange or split the colour meshes. Map navy, lime and grey to the appropriate AMS Lite slots. Standard geometry 3MF, not a sliced print profile.

## Print and assembly

- Start with the 0.4 mm nozzle, 0.16 mm layers, 3 walls, 15% infill, and the correct build plate and filament profiles.
- The body hinge uses a tapered pin and eye with 0.60 mm radial and 0.80 mm axial clearance; the exterior shell gap is 4.3 mm at the neutral pose. The close-fitting shells have internal hinge reliefs. Inspect the layers through the internal relief roof above the eye and pin bridge; do not allow support material to fill the captive gap. Check the slicer preview carefully for open clearance throughout the joints; disable supports within hinges and sockets. The short upper pin bridges must remain free of fused support material. Use selective supports only where needed for the head/bill or shell.
- Print the body as one arranged captive chain. The head and wings print separately and seat over body pegs; sockets have 0.45 mm radial clearance. They turn and lift off deliberately, not snap-lock or glued. Gently try each hinge only after cooling; do not force fused hinges.
- Test fit and joint freedom on a first prototype; adjustments depend on actual filament calibration, layer height, extrusion and shrinkage. Do not mix PLA and PETG. Do not scale the file in the slicer (that would also scale the clearances).
- Decorative collectible only. The removable parts are potential choking hazards. Not a toy, flotation device or water-safety aid.

## Parametric construction

Edit `flex-parameters.json` to change joint locations, envelope, exterior shell gap, pin clearances and plug clearances. Adjust the manifest's target assembled length and expected number of components/joints for design changes. Parameters are in millimetres. Run `python3 scripts/build_blender_models.py` from the repo root with Blender 4.3.2 installed, using a clean build folder.

The joint-check report checks sampled body angles of ±8° and ±4° plus neutral, the whole chain in three poses, and separate head/wing pivot sweeps at ±15°, ±8° and neutral (with a 0.10 mm seat lift to exclude deliberate plane contact). These are geometric intersection checks, not continuous collision guarantees, physical fit, printability, strength, or safety certification. The print layout intentionally has eight separate surface components: five body links and three plug-on pieces.
