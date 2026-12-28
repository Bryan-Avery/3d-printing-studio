import pathlib, sys, zipfile, json, re, xml.etree.ElementTree as E
p=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(p) as z:
    print("Output files:", z.namelist())
    config=json.loads(z.read("Metadata/project_settings.config"))
    print("Printer:",config.get("printer_settings_id"))
    print("Layer height:",config.get("layer_height"))
    print("Filament colours:",config.get("filament_colour"))
    print("Filament profiles:",config.get("filament_settings_id"))
    print("Supports:",config.get("enable_support"))
    for n in z.namelist():
        if n.endswith("slice_info.config"):
            print("SLICE INFO:",z.read(n).decode())
    gcode=[n for n in z.namelist() if re.search(r"/plate_\d+\.gcode$",n)]
    assert len(gcode)==1, f"Expected one sliced plate: {gcode}"
    g=z.read(gcode[0]).decode(errors="replace")
    assert len(g)>10000, "G-code is suspiciously short"
    print("G-code bytes:",len(g))
    tools=sorted(set(re.findall(r"^T([0-3])\b",g,re.M)))
    print("Tool selection commands:",tools)
    types=sorted(set(re.findall(r"^;\s*(?:FEATURE|TYPE):\s*(.+)",g,re.M)))
    print("Feature types:",types)
    assert "A1" in config["printer_settings_id"], "Not A1"
    assert len(config["filament_colour"]) == 3, "Expected three configured slots"
    assert all(t in tools for t in ["0","1","2"]), "Three filament tool selections not verified"
    assert not any("support" in x.lower() for x in types), "Unexpected support toolpaths"
    print("PASS: one A1 plate, three colour selections, no support features")
