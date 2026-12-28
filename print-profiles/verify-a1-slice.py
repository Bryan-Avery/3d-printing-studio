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

# Verify support placement and inspect nominal hinge-gap centreline.
import math
with zipfile.ZipFile(p) as archive:
    root=E.fromstring(archive.read("3D/3dmodel.model"))
    ms=E.fromstring(archive.read("Metadata/model_settings.config"))
    body=next(o for o in ms.findall("object") if any(m.get("key")=="name" and "linked body" in m.get("value","") for m in o.findall("metadata")))
    tr=next(i for i in root.findall(".//{*}build/{*}item") if i.get("objectid")==body.get("id")).get("transform").split()
    assert len(tr)==12 and list(map(float,tr[:9]))==[1,0,0,0,1,0,0,0,1]
    tx,ty,tz=map(float,tr[-3:])
    print("Body instance translation:",tx,ty,tz)
    info=E.fromstring(archive.read("Metadata/slice_info.config"))
    assert any(e.get("key")=="outside" and e.get("value")=="false" for e in info.findall(".//metadata")), "Plate extends beyond build area"
    support_flags={next(m.get("value") for m in o.findall("metadata") if m.get("key")=="name"):next((m.get("value") for m in o.findall("metadata") if m.get("key")=="enable_support"),"0") for o in ms.findall("object")}
    print("Object support settings:",support_flags)
    assert len([v for v in support_flags.values() if v=="1"])==1
    assert support_flags["Tayka Flex head"]=="1"
centers=[(tx,ty+j) for j in (-12,12,36,57)]
x=y=zpos=0.0
relative_e=True;relative_xyz=False;epos=0.;feature="";layer_height=.16
support_moves=0; support_near_hinge=0; support_min=[float("inf")]*4
crossings=[0]*4; hinge_moves=[0]*4; crossing_samples=[]
support_bounds=[float("inf"),float("inf"),-float("inf"),-float("inf")]
def distance_segment(ax,ay,bx,by,cx,cy):
    dx=bx-ax;dy=by-ay
    t=max(0,min(1,((cx-ax)*dx+(cy-ay)*dy)/(dx*dx+dy*dy))) if dx or dy else 0
    return math.hypot(ax+t*dx-cx,ay+t*dy-cy)
def path_points(code,v,x,y,xx,yy):
    if code in ("G2","G3") and "I" in v and "J" in v:
        cx=x+v["I"];cy=y+v["J"];r=math.hypot(x-cx,y-cy)
        a=math.atan2(y-cy,x-cx);b=math.atan2(yy-cy,xx-cx)
        delta=(b-a)%(2*math.pi) if code=="G3" else -((a-b)%(2*math.pi))
        if abs(delta)<1e-9 and r>1e-6:delta=2*math.pi*(1 if code=="G3" else -1)
        n=max(1,min(2000,math.ceil(abs(delta)*r/.2)))
        return [(x,y)]+[(cx+r*math.cos(a+delta*i/n),cy+r*math.sin(a+delta*i/n)) for i in range(1,n)]+[(xx,yy)]
    return [(x,y),(xx,yy)]
pattern=re.compile(r"([XYZ EIJ])([+-]?(?:\d+(?:\.\d*)?|\.\d+))".replace(" ",""))
for line in g.splitlines():
    m=re.match(r";\s*(?:FEATURE|TYPE):\s*(.+)",line)
    if m: feature=m[1].lower()
    m=re.match(r";\s*LAYER_HEIGHT:\s*(.+)",line)
    if m:
        try:layer_height=float(m[1])
        except ValueError:pass
    cmd=line.split(";",1)[0].strip()
    if not cmd:continue
    code=cmd.split()[0]
    if code=="M82":relative_e=False
    if code=="M83":relative_e=True
    if code=="G90":relative_xyz=False
    if code=="G91":relative_xyz=True
    if code=="G92":
        v={k:float(n) for k,n in pattern.findall(cmd)}
        epos=v.get("E",epos);x=v.get("X",x);y=v.get("Y",y);zpos=v.get("Z",zpos)
        continue
    if code not in ("G0","G1","G2","G3"):continue
    v={k:float(n) for k,n in pattern.findall(cmd)}
    xx=(x+v.get("X",0)) if relative_xyz else v.get("X",x)
    yy=(y+v.get("Y",0)) if relative_xyz else v.get("Y",y)
    zz=(zpos+v.get("Z",0)) if relative_xyz else v.get("Z",zpos)
    e=v.get("E",0) if relative_e else v.get("E",epos)-epos
    if not relative_e:epos=v.get("E",epos)
    if e>0 and (xx!=x or yy!=y or (code in ("G2","G3") and ("I" in v or "J" in v))):
        is_support="support" in feature
        is_model=0.19<=zz<=7.2+tz and any(k in feature for k in ("wall","infill","surface","bridge"))
        if is_support or is_model:
            pts=path_points(code,v,x,y,xx,yy)
            minx=min(q[0] for q in pts);maxx=max(q[0] for q in pts)
            miny=min(q[1] for q in pts);maxy=max(q[1] for q in pts)
            if is_support:
                support_moves+=1
                support_bounds=[min(support_bounds[0],minx),min(support_bounds[1],miny),max(support_bounds[2],maxx),max(support_bounds[3],maxy)]
                for j,(jx,jy) in enumerate(centers):
                    d=min(distance_segment(*a,*b,jx,jy) for a,b in zip(pts,pts[1:]))
                    support_min[j]=min(support_min[j],d)
                    if d<8 and zz<10+tz:support_near_hinge+=1
            if is_model:
                midz=max(0,zz-tz-layer_height*.5)
                r=4-1.5*midz/1.6 if midz<1.6 else 2.5 if midz<5.6 else 2.5+1.5*(midz-5.6)/1.6
                gap=r+.30
                for j,(jx,jy) in enumerate(centers):
                    if minx>jx+8 or maxx<jx-8 or miny>jy+8 or maxy<jy-8:continue
                    d=min(distance_segment(*a,*b,jx,jy) for a,b in zip(pts,pts[1:]))
                    far=max(math.hypot(px-jx,py-jy) for px,py in pts)
                    if d<8:hinge_moves[j]+=1
                    if d<=gap<=far:
                        crossings[j]+=1
                        if len(crossing_samples)<15:crossing_samples.append((j+1,round(zz,3),feature,round(d,3),round(far,3),round(gap,3),cmd))
    x,y,zpos=xx,yy,zz
print("Support extrusion moves:",support_moves)
print("Support XY bounds:",[round(a,3) for a in support_bounds])
print("Minimum support-path centreline distance to hinges (mm):",[round(a,3) for a in support_min])
print("Support moves within 8mm of hinge centres below 10mm:",support_near_hinge)
print("Model extrusion moves near each hinge:",hinge_moves)
print("Model extrusion centreline crossings of nominal radial clearance midpoint:",crossings)
print("Crossing samples:",crossing_samples)
assert support_moves>0 and all(n>0 for n in hinge_moves), "Missing expected toolpaths"
assert support_near_hinge==0, "Support material near captive hinge"
assert max(support_bounds[2]-support_bounds[0], support_bounds[3]-support_bounds[1]) < 85, "Support spread needs review"
assert min(support_min)>8, "Support paths too close to a hinge"
assert not any(crossings), "Nominal radial clearance centreline crossings detected"
print("PASS: supports stay away from all four captive hinges and no model extrusion centreline crosses the nominal radial gap midpoint.")
log=p.with_name("slice.log")
if log.exists():
    assert not re.search(r"found (?:NON_CRITICAL|CRITICAL) slicing warnings|has floating regions",log.read_text(),re.I), "Slicer reports a printability warning"
    print("PASS: no Bambu slicing printability warnings reported")
