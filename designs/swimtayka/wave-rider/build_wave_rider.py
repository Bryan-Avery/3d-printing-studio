"""Original Wave Rider prototype; run with Blender 4.3 in background."""
import bpy, math, os, sys, struct, json, zipfile
from mathutils import Vector
import bmesh
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring

OUT=Path(os.environ.get("WAVE_OUT", str(Path(__file__).parent))).resolve()
OUT.mkdir(parents=True, exist_ok=True)
PARTS=OUT / "parts"
PARTS.mkdir(exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for m in list(bpy.data.materials):
    bpy.data.materials.remove(m)

def material(name, hex):
    c=[int(hex[i:i+2],16)/255 for i in (0,2,4)]
    lin=[v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4 for v in c]
    m=bpy.data.materials.new(name); m.diffuse_color=(*lin,1); m.use_nodes=True
    bs=m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value=(*lin,1); bs.inputs["Roughness"].default_value=.37
    return m
MATS={"navy":material("01 | PETG Basic – Navy Blue #30604","17365D"),
      "lime":material("02 | PETG Matte – Lime #35500","AEDC35"),
      "grey":material("03 | PETG Basic – Gray #30107","858B91")}
HEX={"navy":"17365D","lime":"AEDC35","grey":"858B91"}

def active(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True); bpy.context.view_layer.objects.active=o

def apply_transform(o):
    active(o); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o

def smooth(o):
    for p in o.data.polygons: p.use_smooth=True
    return o

def ell(name, loc, scale, rot=(0,0,0), seg=40, rings=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, location=loc)
    o=bpy.context.object;o.name=name;o.scale=scale;o.rotation_euler=[math.radians(v) for v in rot]
    return smooth(apply_transform(o))

def box(name, loc, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o=bpy.context.object;o.name=name;o.dimensions=size
    return apply_transform(o)

def boolop(a,b,op, remove=True):
    if a is None:
        if op=="UNION":
            if remove: return b
            n=b.copy();n.data=b.data.copy();bpy.context.collection.objects.link(n);return n
        return None
    active(a)
    mod=a.modifiers.new("Exact "+op,"BOOLEAN");mod.operation=op;mod.solver="EXACT";mod.object=b
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if remove: bpy.data.objects.remove(b,do_unlink=True)
    if not a.data.polygons:
        bpy.data.objects.remove(a,do_unlink=True); return None
    return a

def union(objs):
    o=None
    for nxt in objs:
        o=boolop(o,nxt,"UNION")
    return o

def join(objs):
    if not objs: return None
    active(objs[0])
    for o in objs: o.select_set(True)
    bpy.ops.object.join()
    return objs[0]

def voxel_union(objs, voxel=.52, smooth_iters=5):
    o=join(objs)
    active(o)
    mod=o.modifiers.new("Smooth organic union","REMESH");mod.mode="VOXEL";mod.voxel_size=voxel;mod.use_smooth_shade=True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    mod=o.modifiers.new("Smooth sculpt","SMOOTH");mod.factor=.8;mod.iterations=smooth_iters
    bpy.ops.object.modifier_apply(modifier=mod.name)
    mod=o.modifiers.new("Printable mesh simplification","DECIMATE");mod.ratio=.55
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return smooth(o)

def mesh_obj(name, vv, ff):
    m=bpy.data.meshes.new(name);m.from_pydata(vv,[],ff);m.update()
    o=bpy.data.objects.new(name,m);bpy.context.collection.objects.link(o)
    return smooth(o)

def catmull(a,b,c,d,t):
    return .5*((2*b)+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)

def sample_path(keys, steps=7):
    vs=[Vector(k) for k in keys];result=[]
    for i in range(len(vs)-1):
        a=vs[max(i-1,0)];b=vs[i];c=vs[i+1];d=vs[min(i+2,len(vs)-1)]
        for j in range(steps):result.append(catmull(a,b,c,d,j/steps))
    result.append(vs[-1]);return result

# Wave stripe as a flattened, tapered oval sweep following a rounded body.
def wave(side, name, keys):
    samples=sample_path(keys);v=[];f=[];n=12
    for i,s in enumerate(samples):
        y,z,w=s; w=max(.45,w)
        # Front/body ellipsoid: (x/25)^2+((y-4)/33)^2+((z-19)/22)^2=1
        x=side*(25.3*math.sqrt(max(.028,1-((y-4)/33)**2-((z-19)/22)**2))-.15)
        prev=samples[max(0,i-1)];nex=samples[min(len(samples)-1,i+1)]
        dy,dz=nex[0]-prev[0],nex[1]-prev[1];norm=math.hypot(dy,dz) or 1
        ny,nz=-dz/norm,dy/norm
        for k in range(n):
            t=2*math.pi*k/n
            yy=y+ny*w*math.sin(t); zz=z+nz*w*math.sin(t)
            # Move along ellipsoid with the width, ensuring wave sits in the body.
            xx=side*(25.3*math.sqrt(max(.025,1-((yy-4)/33)**2-((zz-19)/22)**2))-.05+1.45*math.cos(t))
            v.append((xx,yy,zz))
    for i in range(len(samples)-1):
        for k in range(n): f.append((i*n+k,i*n+(k+1)%n,(i+1)*n+(k+1)%n,(i+1)*n+k))
    f.append(tuple(reversed(range(n))));f.append(tuple((len(samples)-1)*n+k for k in range(n)))
    o=mesh_obj(name,v,f)
    active(o);bpy.ops.object.mode_set(mode="EDIT");bpy.ops.mesh.select_all(action="SELECT");bpy.ops.mesh.normals_make_consistent(inside=False);bpy.ops.object.mode_set(mode="OBJECT")
    return o

def chest_wave():
    keys=[(-20,19,.65),(-13,15.5,2.0),(-4,16,3.1),(5,21,3.5),(13,22.1,2.6),(19,19.0,.8)]
    points=sample_path(keys,9); vv=[];ff=[];n=16
    for i,s in enumerate(points):
        x,z,w=s
        a=points[max(0,i-1)];b=points[min(len(points)-1,i+1)]
        dx,dz=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dz) or 1
        nx,nz=-dz/length,dx/length
        for k in range(n):
            t=2*math.pi*k/n
            xx=x+nx*w*math.sin(t);zz=z+nz*w*math.sin(t)
            yy=-16-20*math.sqrt(max(.025,1-(xx/22)**2-((zz-19)/20)**2))-0.1+1.6*math.cos(t)
            vv.append((xx,yy,zz))
    for i in range(len(points)-1):
        for k in range(n):ff.append((i*n+k,i*n+(k+1)%n,(i+1)*n+(k+1)%n,(i+1)*n+k))
    ff.append(tuple(reversed(range(n))));ff.append(tuple((len(points)-1)*n+k for k in range(n)))
    obj=mesh_obj("Lime sculpted chest crest",vv,ff)
    active(obj);bpy.ops.object.mode_set(mode="EDIT");bpy.ops.mesh.select_all(action="SELECT");bpy.ops.mesh.normals_make_consistent(inside=False);bpy.ops.object.mode_set(mode="OBJECT")
    return obj

# Rounded body, broad swept wings, raised tail and head.
base_shapes=[
 ell("Chest and body",(0,4,19),(25.3,33,22.5)),
 ell("Front breast",(0,-16,19),(22,20,20)),
 ell("Neck",(0,-17,34),(16.8,17,19)),
 ell("Head",(0,-19,45),(20.1,19.3,20)),
 ell("Tail base",(0,28,23),(14,15,13),rot=(24,0,0)),
 ell("Tail swept tip",(0,37,31),(8.0,8.5,11.5),rot=(30,0,0)),
]
for s in [-1,1]:
    base_shapes.extend([
        ell("Wing root",(s*19.8,6,25),(7.5,19,10.2),rot=(26,0,s*8)),
        ell("Feather upper",(s*22.2,10.8,32.5),(5.6,15,4.7),rot=(34,0,s*9)),
        ell("Feather lower",(s*22.4,7.5,26.5),(5.2,17,4.9),rot=(25,0,s*10)),
    ])
base=voxel_union(base_shapes,.65,5)
# Flat base at z=0.
base=boolop(base,box("Flatten base",(0,0,-52),(180,180,104)),"DIFFERENCE")
base.name="Navy sculpted body"
solids={"navy":base,"lime":None,"grey":None}

def add_layer(key, ob):
    """Colour overlay boolean partition: remove volume from other colours, union into this colour."""
    if ob is None:return
    print("Partition:",key,ob.name,flush=True)
    for other in solids:
        if other!=key and solids[other] is not None:
            solids[other]=boolop(solids[other],ob,"DIFFERENCE",False)
    solids[key]=boolop(solids[key],ob,"UNION")

# Grey face patch with softly rounded cheeks.
face=ell("Grey face patch",(0,-28.4,43.1),(16.3,10.4,14.6))
add_layer("grey",face)

# Cap, truncated dome. Cap rim built as overlaid ellipsoid band with clipped upper/lower boundaries.
cap=ell("Swim cap dome",(0,-19,48.5),(21.3,20.6,22.1),seg=56,rings=32)
cap=boolop(cap,box("Cap lower trim",(0,-19,0),(100,100,105)),"DIFFERENCE")
rim=ell("Cap lower rim",(0,-19,52.7),(21.25,20.1,3.0),seg=56,rings=24)
cap=boolop(cap,rim,"UNION")
add_layer("lime",cap)

# Integrated lime bill with broad smiling contour.
bill=union([
 ell("Upper bill",(0,-39.1,38.4),(12.6,10.8,4.7),rot=(-5,0,0)),
 ell("Lower bill",(0,-38.0,34.9),(11.0,9.0,3.8),rot=(3,0,0)),
])
add_layer("lime",bill)

# Lime tapered waves along lower sides and a lime accent on turned tail.
for s in [-1,1]:
    add_layer("lime",wave(s,"Lower wave stripe",[(-22,9.6,.55),(-13,7.9,1.5),(-4,9.4,2.7),(6,13,2.7),(15,14.7,1.8),(24,13,1.3),(30,18,.45)]))
    add_layer("lime",wave(s,"Upper wave stripe",[(-24,16,.45),(-16,14.2,2.1),(-7,16.5,2.65),(4,20.5,2.3),(13,22.3,1.45),(21,20.7,.5)]))
add_layer("lime",chest_wave())
add_layer("lime",ell("Wave-tail accent",(0,40.0,33.6),(6.3,5.7,7.0),rot=(27,0,0)))

# Goggles and strap: wide pads, bridge, swept straps, eyebrows, navy smile.
navy_detail=[
 ell("Bridge",(0,-38.0,49.0),(4.6,3.2,1.9)),
 ell("Smile mouth",(0,-48.0,36.6),(8.2,2.3,1.2),rot=(1,0,0)),
]
for s in [-1,1]:
    navy_detail += [
        ell("Goggle outer",(s*8.6,-35.5,48.5),(8.6,5.0,7.1),rot=(0,0,s*-9)),
        ell("Goggle strap",(s*17.2,-24.4,48.5),(3.2,11.5,2.4),rot=(3,0,s*-12)),
        ell("Eyebrow",(s*8.6,-34.1,55.4),(5.1,2.2,1.35),rot=(0,s*12,0)),
    ]
# Text is contoured onto front of cap, readable with thick bold strokes.
curve=bpy.data.curves.new("SwimTayka","FONT");curve.body="SwimTayka";curve.align_x="CENTER";curve.align_y="CENTER"
curve.size=4.7;curve.extrude=.72;curve.bevel_depth=.06;curve.bevel_resolution=1
font_candidates=["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]
for p in font_candidates:
    if Path(p).exists():curve.font=bpy.data.fonts.load(p);break
txt=bpy.data.objects.new("Raised SwimTayka cap lettering",curve);bpy.context.collection.objects.link(txt)
active(txt);bpy.ops.object.convert(target="MESH");txt=bpy.context.object
for v in txt.data.vertices:
    x,y,depth=v.co; x*=.97;z=59.1+y
    # cap front at this x and z; offset lettering through interface for a solid colour split
    surface=-19-20.6*math.sqrt(max(.03,1-(x/21.3)**2-((z-48.5)/22.1)**2))
    v.co=(x,surface-depth-.30,z)
txt.data.update()
# Transform has positive determinant for (x, -depth, y), preserve outward normals.
# The generated font is a separate solid overlay. Voxel-remesh it first to
# remove any font tessellation overlaps before applying colour booleans.
txt=voxel_union([txt],.13,1)
add_layer("navy",union(navy_detail))

# Vivid goggle rims, grey eye lenses and expressive navy pupils.
add_layer("lime",union([ell("Lime goggle surround",(s*8.55,-39.1,48.6),(7.1,3.1,5.7)) for s in [-1,1]]))
add_layer("grey",union([ell("Grey lens",(s*8.55,-41.0,48.6),(5.55,2.2,4.35)) for s in [-1,1]]))
add_layer("navy",union([ell("Navy pupil",(s*8.55-.5,-42.65,48.5),(2.65,1.65,3.65),seg=32,rings=20) for s in [-1,1]]))
add_layer("grey",union([ell("Grey pupil glint",(s*8.55-1.2,-43.88,50.0),(.95,.85,1.1),seg=24,rings=16) for s in [-1,1]]))

add_layer("navy",txt)

# Scale actual assembly to 90 mm nose-to-tail, keep coordinates identical by colour.
allv=[v.co.copy() for o in solids.values() for v in o.data.vertices]
miny=min(v.y for v in allv);maxy=max(v.y for v in allv)
minz=min(v.z for v in allv);factor=90/(maxy-miny);center_y=(miny+maxy)/2
for key,o in solids.items():
    assert o is not None
    o.name=key.upper()+" | Wave Rider aligned print region"
    for v in o.data.vertices:
        v.co.x*=factor;v.co.y=(v.co.y-center_y)*factor;v.co.z=(v.co.z-minz)*factor
    o.data.materials.clear();o.data.materials.append(MATS[key]);smooth(o)
    for p in o.data.polygons: p.material_index=0
    # Triangulate and merge extremely close vertices (sub-micron in mm units).
    active(o)
    bpy.ops.object.mode_set(mode="EDIT");bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.00001);bpy.ops.mesh.normals_make_consistent(inside=False);bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY",ngon_method="BEAUTY")
    bpy.ops.object.mode_set(mode="OBJECT")
    bm=bmesh.new();bm.from_mesh(o.data)
    dangling=[f for f in bm.faces if sum(len(e.link_faces)==1 for e in f.edges)==2
              and sum(len(e.link_faces)>2 for e in f.edges)==1]
    if dangling:
        print("Repairing dangling Boolean slivers",key,len(dangling),flush=True)
        bmesh.ops.delete(bm,geom=dangling,context="FACES")
        loose=[v for v in bm.verts if not v.link_faces]
        if loose:bmesh.ops.delete(bm,geom=loose,context="VERTS")
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.to_mesh(o.data);o.data.update()
    bm.free()
    print(key, len(o.data.vertices),len(o.data.polygons),flush=True)

# Binary STL writer with original shared coordinate system intact.
def save_stl(o,path):
    o.data.calc_loop_triangles()
    with open(path,"wb") as f:
        f.write(b"SwimTayka Wave Rider; millimeters".ljust(80,b"\0"))
        f.write(struct.pack("<I",len(o.data.loop_triangles)))
        for t in o.data.loop_triangles:
            a,b,c=[o.data.vertices[i].co for i in t.vertices]
            normal=(b-a).cross(c-a)
            if normal.length>0:normal.normalize()
            f.write(struct.pack("<12fH",*normal,*a,*b,*c,0))
for k,o in solids.items():save_stl(o,PARTS/(k+".stl"))

# Native 3MF assembly with three component objects and core material properties.
ns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
model=Element("model",{"xmlns":ns,"unit":"millimeter","xml:lang":"en-GB"})
res=SubElement(model,"resources")
m=SubElement(res,"basematerials",{"id":"1"})
for k in ("navy","lime","grey"):SubElement(m,"base",{"name":k+" PETG","displaycolor":"#"+HEX[k]+"FF"})
for i,(k,o) in enumerate(solids.items(),2):
    obj=SubElement(res,"object",{"id":str(i),"type":"model","name":k.upper(),"pid":"1","pindex":str(("navy","lime","grey").index(k))})
    mesh=SubElement(obj,"mesh");vertices=SubElement(mesh,"vertices")
    for v in o.data.vertices:SubElement(vertices,"vertex",dict(zip(("x","y","z"),[format(q,".8g") for q in v.co])))
    tris=SubElement(mesh,"triangles")
    o.data.calc_loop_triangles()
    for t in o.data.loop_triangles:SubElement(tris,"triangle",dict(zip(("v1","v2","v3"),map(str,t.vertices))))
assembly=SubElement(res,"object",{"id":"5","type":"model","name":"Tayka Wave Rider"})
cs=SubElement(assembly,"components")
for i in (2,3,4):SubElement(cs,"component",{"objectid":str(i)})
build=SubElement(model,"build");SubElement(build,"item",{"objectid":"5"})
with zipfile.ZipFile(OUT/"Tayka_Wave_Rider.3mf","w",zipfile.ZIP_DEFLATED) as f:
    f.writestr("[Content_Types].xml",'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    f.writestr("_rels/.rels",'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    f.writestr("3D/3dmodel.model",tostring(model,encoding="utf-8",xml_declaration=True))

# Save editable source without cameras or floor, then render a studio image of the actual meshes.
bpy.context.scene.unit_settings.system="METRIC";bpy.context.scene.unit_settings.scale_length=.001
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Tayka_Wave_Rider.blend"))
# Render floor, camera, lights (excluded from native model source).
floor_mat=material("Preview studio surface","E8E4DF")
bpy.ops.mesh.primitive_plane_add(size=1000, location=(0,0,-.15))
bpy.context.object.data.materials.append(floor_mat)
def aim(o,point): o.rotation_euler=(Vector(point)-o.location).to_track_quat("-Z","Y").to_euler()
def light(name,loc,power,size):
    d=bpy.data.lights.new(name,type="AREA");d.energy=power;d.shape="DISK";d.size=size
    o=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(o);o.location=loc;aim(o,(0,0,28));return o
# Lux-like setup with positions in model units.
light("Softbox key",(75,-110,165),640000,105)
light("Fill",(-100,-70,100),380000,110)
light("Rim",(55,100,125),760000,80)
camera=bpy.data.cameras.new("Preview");cam=bpy.data.objects.new("Preview",camera);bpy.context.collection.objects.link(cam)
cam.location=(125,-150,105);aim(cam,(0,0,31));camera.type="ORTHO";camera.ortho_scale=105
scene=bpy.context.scene;scene.camera=cam
scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=40
scene.cycles.use_denoising=False
scene.world.color=(.12,.12,.12)
scene.render.resolution_x=1000;scene.render.resolution_y=1000;scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG";scene.render.filepath=str(OUT/"Tayka_Wave_Rider_Preview.png")
scene.view_settings.view_transform="AgX";scene.render.film_transparent=False
bpy.ops.render.render(write_still=True)
