import json, sys, zipfile, pathlib, xml.etree.ElementTree as ET
from collections import defaultdict

root, src, work = map(pathlib.Path, sys.argv[1:])
work.mkdir(parents=True, exist_ok=True)
profile_root = next(p.parent.parent for p in root.rglob("Bambu Lab A1 0.4 nozzle.json") if p.parent.name == "machine")
print("Factory profiles:", profile_root, flush=True)
def resolve(file, seen=()):
    if file in seen:
        raise ValueError(f"cyclic preset: {file}")
    data = json.loads(file.read_text())
    merged = {}
    def locate(name):
        direct = file.parent / (name + ".json")
        if direct.is_file(): return direct
        choices = list(profile_root.rglob(name + ".json"))
        if not choices: raise FileNotFoundError(name)
        return sorted(choices, key=lambda p: (p.parent != file.parent, "full" not in p.parent.name, str(p)))[0]
    if data.get("inherits"):
        merged.update(resolve(locate(data["inherits"]), seen+(file,)))
    for item in data.get("include", []):
        merged.update(resolve(locate(item), seen+(file,)))
    merged.update(data)
    for key in ("inherits", "include"):
        merged.pop(key, None)
    return merged

def preset(kind, name):
    path = profile_root / kind / (name+".json")
    if not path.exists():
        print("Matching factory presets:", [str(p.name) for p in (profile_root/kind).glob("*A1*")], flush=True)
        raise FileNotFoundError(path)
    d = resolve(path)
    print("Resolved", name, len(d), "keys", flush=True)
    return d

machine = preset("machine", "Bambu Lab A1 0.4 nozzle")
process = preset("process", "0.16mm High Quality @BBL A1")
filament_dir = profile_root / "filament"
def petg(name):
    paths = [filament_dir/(name+" @BBL A1 0.4 nozzle.json"), filament_dir/(name+" @BBL A1.json")]
    for p in paths:
        if p.exists(): return resolve(p)
    print([p.name for p in filament_dir.glob("*PETG*A1*")], flush=True)
    raise FileNotFoundError(name)
filaments = [petg("Bambu PETG Basic"), petg("Bambu PETG Matte"), petg("Bambu PETG Basic")]
colors = ["#132B4F", "#A3DA27", "#858B91"]
process.update({"layer_height":"0.16","wall_loops":"3","sparse_infill_density":"15%","enable_support":"0","support_type":"tree(auto)","support_on_build_plate_only":"1","brim_type":"no_brim","enable_prime_tower":"1","enable_arc_fitting":"0"})
# Use machine, process and three original Bambu PETG factory profiles.
metadata = {"type","name","from","setting_id","instantiation","description","compatible_printers","compatible_prints","compatible_printers_condition","compatible_prints_condition","renamed_from"}
config = {k:v for p in (machine,process) for k,v in p.items() if k not in metadata}
for k in set().union(*(f.keys() for f in filaments)) - metadata:
    values = [f.get(k) for f in filaments]
    if all(isinstance(v,list) and len(v)==1 for v in values): config[k] = [v[0] for v in values]
    elif all(v==values[0] for v in values): config[k]=values[0]
config.update({"printer_settings_id":machine["name"],"print_settings_id":process["name"],"filament_settings_id":[f["name"] for f in filaments],"filament_ids":[f.get("filament_id","") for f in filaments],"filament_colour":colors,"filament_type":["PETG"]*3,"curr_bed_type":"Textured PEI Plate","version":"02.09.02.65"})
for name, d in [("machine",machine),("process",process)]+[(f"filament{i}",f) for i,f in enumerate(filaments,1)]:
    (work/(name+".json")).write_text(json.dumps(d,indent=2))
# Preserve the released meshes and build-component relationships. Add studio-specific material slots and bed placement.
NS="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
ET.register_namespace("",NS)
with zipfile.ZipFile(src) as z:
    data={n:z.read(n) for n in z.namelist()}
model=ET.fromstring(data["3D/3dmodel.model"])
app=ET.Element(f"{{{NS}}}metadata",{"name":"Application"})
app.text="BambuStudio-02.09.02.65"
model.insert(0,app)
model.insert(1,ET.Element(f"{{{NS}}}metadata",{"name":"BambuStudio:3mfVersion"}))
model[1].text="1"
model.set("xmlns:BambuStudio","http://schemas.bambulab.com/package/2021")
verts=[tuple(float(v.get(a)) for a in ("x","y","z")) for v in model.findall(".//{*}vertex")]
lo=[min(v[i] for v in verts) for i in range(3)]
hi=[max(v[i] for v in verts) for i in range(3)]
tx,ty=128-(lo[0]+hi[0])/2,128-(lo[1]+hi[1])/2
# Classify triangles by separated physical print layout regions. Retain original geometry and all colour boundaries.
def region(v):
    x,y,z=map(float,(v.get("x"),v.get("y"),v.get("z")))
    if x>40 and y<0: return "head"
    if x<-45: return "wing-left"
    if x>45 and y>0: return "wing-right"
    if -36<x<36: return "body"
    raise ValueError(f"Unexpected mesh location: {x}, {y}, {z}")
resources=model.find("{*}resources")
build=model.find("{*}build")
source=[ob for ob in resources.findall("{*}object") if ob.find("{*}mesh") is not None]
for ob in resources.findall("{*}object"): resources.remove(ob)
for item in list(build): build.remove(item)
settings=ET.Element("config")
def meta(parent,key,value):
    ET.SubElement(parent,"metadata",key=key,value=str(value))
plate=ET.SubElement(settings,"plate")
meta(plate,"plater_id","1")
meta(plate,"plater_name","Selective head supports A1 test")
next_id=10
original_count=0
new_count=0
for n in source: original_count+=len(n.findall(".//{*}triangle"))
for group, label in (("body","Tayka Flex linked body"),("head","Tayka Flex head"),("wing-left","Tayka Flex left wing"),("wing-right","Tayka Flex right wing")):
    assembly_id=str(next_id);next_id+=1
    obj=ET.Element("object",id=assembly_id);settings.insert(len(settings)-1,obj)
    meta(obj,"name",label);meta(obj,"extruder",1)
    meta(obj,"enable_support",1 if group=="head" else 0)
    assembly=ET.Element(f"{{{NS}}}object",id=assembly_id,type="model",name=label)
    components=ET.SubElement(assembly,f"{{{NS}}}components")
    for slot, original in enumerate(source,1):
        vs=original.findall(".//{*}vertex"); triangles=original.findall(".//{*}triangle")
        ids=[region(v) for v in vs]
        tris=[]
        for tri in triangles:
            idx=[int(tri.get(k)) for k in ("v1","v2","v3")]
            groups={ids[i] for i in idx}
            assert len(groups)==1, "Triangle crosses physical region"
            if group in groups: tris.append(idx)
        if not tris: continue
        new_count+=len(tris)
        used=sorted(set(i for tri in tris for i in tri));remap={old:i for i,old in enumerate(used)}
        vid=str(next_id);next_id+=1
        color_obj=ET.SubElement(resources,f"{{{NS}}}object",id=vid,type="model",name=original.get("name"),pid="1",pindex=str(slot-1))
        mesh=ET.SubElement(color_obj,f"{{{NS}}}mesh")
        vs_out=ET.SubElement(mesh,f"{{{NS}}}vertices");ts_out=ET.SubElement(mesh,f"{{{NS}}}triangles")
        for i in used: ET.SubElement(vs_out,f"{{{NS}}}vertex",vs[i].attrib)
        for tri in tris: ET.SubElement(ts_out,f"{{{NS}}}triangle",dict(zip(("v1","v2","v3"),[str(remap[i]) for i in tri])))
        ET.SubElement(components,f"{{{NS}}}component",objectid=vid)
        part=ET.SubElement(obj,"part",id=vid,subtype="normal_part")
        meta(part,"name",original.get("name"));meta(part,"extruder",slot)
    resources.append(assembly)
    ET.SubElement(build,f"{{{NS}}}item",objectid=assembly_id,transform=f"1 0 0 0 1 0 0 0 1 {tx} {ty} {-lo[2]}")
    inst=ET.SubElement(plate,"model_instance")
    for k,v in (("object_id",assembly_id),("instance_id",0),("identify_id",assembly_id)): meta(inst,k,v)
assert original_count==new_count
print("All",new_count,"original triangles preserved across four objects; head supports only",flush=True)
data["3D/3dmodel.model"]=ET.tostring(model,encoding="utf-8",xml_declaration=True)
data["Metadata/model_settings.config"]=ET.tostring(settings,encoding="utf-8",xml_declaration=True)
data["Metadata/project_settings.config"]=json.dumps(config,indent=2).encode()
types=ET.fromstring(data["[Content_Types].xml"])
ET.SubElement(types,"{http://schemas.openxmlformats.org/package/2006/content-types}Default",Extension="config",ContentType="application/octet-stream")
data["[Content_Types].xml"]=ET.tostring(types,encoding="utf-8",xml_declaration=True)
with zipfile.ZipFile(work/"a1-test-input.3mf","w",zipfile.ZIP_DEFLATED) as z:
    for n,d in data.items(): z.writestr(n,d)
print("Geometry bounds",lo,hi,"translation",tx,ty,flush=True)
print("Filament slots:",[(f["name"],c) for f,c in zip(filaments,colors)],flush=True)
