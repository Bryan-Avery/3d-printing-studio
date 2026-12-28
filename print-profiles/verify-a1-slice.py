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
    assert any("support" in x.lower() for x in types), "Expected support toolpaths for head"
    print("PASS: one A1 plate, three colour selections, selective support features")

# Check the actual support moves and hinge annuli in machine coordinates.
# The source project keeps its layout by disabling arrange; expected hinge center translation is 119.8076668,120.23002435.
import math
cx=119.8076668
centers=[(cx,120.23002435+y) for y in (-12,12,36,57)]
x=y=zpos=0.0
relative_e=True; epos=0.0; feature=""
support_moves=0; support_near_hinge=0; support_min=[float("inf")]*4
crossings=[0]*4; hinge_moves=[0]*4
support_bounds=[float("inf"),float("inf"),-float("inf"),-float("inf")]
def distance_segment(ax,ay,bx,by,cx,cy):
    dx=bx-ax;dy=by-ay
    t=max(0,min(1,((cx-ax)*dx+(cy-ay)*dy)/(dx*dx+dy*dy))) if dx or dy else 0
    return math.hypot(ax+t*dx-cx,ay+t*dy-cy)
for line in g.splitlines():
    m=re.match(r";\s*(?:FEATURE|TYPE):\s*(.+)",line)
    if m: feature=m[1].lower()
    cmd=line.split(";",1)[0].strip()
    if not cmd:continue
    if cmd.startswith("M82"):relative_e=False
    if cmd.startswith("M83"):relative_e=True
    if cmd.startswith("G92 E"):
        epos=float(cmd.split("E")[1].split()[0]);continue
    if not re.match(r"^G[01]\b",cmd):continue
    v={k:float(n) for k,n in re.findall(r"([XYZE])(-?\d+(?:\.\d+)?)",cmd)}
    if not v:continue
    xx=v.get("X",x);yy=v.get("Y",y);zz=v.get("Z",zpos)
    e=v.get("E",0) if relative_e else v.get("E",epos)-epos
    if not relative_e:epos=v.get("E",epos)
    if e>0 and (xx!=x or yy!=y):
        if "support" in feature:
            support_moves+=1
            support_bounds=[min(support_bounds[0],x,xx),min(support_bounds[1],y,yy),max(support_bounds[2],x,xx),max(support_bounds[3],y,yy)]
            for j,(jx,jy) in enumerate(centers):
                d=distance_segment(x,y,xx,yy,jx,jy)
                support_min[j]=min(support_min[j],d)
                if d<8 and zz<10:support_near_hinge+=1
        if 0.19<=zz<=7.2 and any(k in feature for k in ("wall","infill","surface","bridge")):
            midz=max(0,zz-.08)
            r=4-1.5*midz/1.6 if midz<1.6 else 2.5 if midz<5.6 else 2.5+1.5*(midz-5.6)/1.6
            gap=r+.30
            for j,(jx,jy) in enumerate(centers):
                if min(x,xx)>jx+8 or max(x,xx)<jx-8 or min(y,yy)>jy+8 or max(y,yy)<jy-8:continue
                d=distance_segment(x,y,xx,yy,jx,jy)
                far=max(math.hypot(x-jx,y-jy),math.hypot(xx-jx,yy-jy))
                if d<8:hinge_moves[j]+=1
                if d<=gap<=far:crossings[j]+=1
    x,y,zpos=xx,yy,zz
print("Support extrusion moves:",support_moves)
print("Support XY bounds:",support_bounds)
print("Minimum support-path centreline distance to hinges (mm):",support_min)
print("Support moves within 8mm of hinge centres below 10mm:",support_near_hinge)
print("Model extrusion moves near each hinge:",hinge_moves)
print("Model extrusion centreline crossings of nominal radial clearance midpoint:",crossings)
assert support_moves>0 and all(n>0 for n in hinge_moves), "Missing expected toolpaths"
assert support_near_hinge==0, "Support material near captive hinge"
assert max(support_bounds[2]-support_bounds[0], support_bounds[3]-support_bounds[1]) < 85, "Support spread needs review"
print("PASS: supports stay away from all four captive hinges; clearance crossing counts require review.")
