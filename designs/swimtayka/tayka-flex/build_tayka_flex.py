"""Tayka Flex articulated prototype; run with Blender 4.3 in background."""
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

from mathutils import Matrix
from mathutils.bvhtree import BVHTree

# All values in mm. Modify the envelope, gap or spacing in flex-parameters.json.
P=json.loads((Path(__file__).parent/"flex-parameters.json").read_text())
JOINTS=P["joint_centres_y"]
CLEARANCE=P["radial_clearance_mm"]
AXIAL=P["axial_clearance_mm"]
ANGLE=P["joint_sweep_degrees"]
assert 3 <= len(JOINTS) <= 6 and CLEARANCE >= .4 and AXIAL >= .5
assert all(b-a > 19 for a,b in zip(JOINTS,JOINTS[1:]))
PIN_PROFILE=[(0,4.0),(1.6,2.5),(5.6,2.5),(7.2,4.0),(9.5,4.0)]
RING_HEIGHT=7.2
RING_OUTER=6.2
RING_PROFILE=[(z,r+CLEARANCE) for z,r in PIN_PROFILE if z<=RING_HEIGHT]
N=64
# Same mesh builder for tapered printable pin and cutting tool.
def lathe(name, x, y, profile, inner=None):
    loops=len(profile); vv=[];ff=[]
    for z,r in profile:
        vv.extend((x+r*math.cos(2*math.pi*i/N),y+r*math.sin(2*math.pi*i/N),z) for i in range(N))
    for j in range(loops-1):
        for i in range(N):ff.append((j*N+i,j*N+(i+1)%N,(j+1)*N+(i+1)%N,(j+1)*N+i))
    ff.append(tuple(reversed(range(N))))
    ff.append(tuple((loops-1)*N+i for i in range(N)))
    return mesh_obj(name,vv,ff)

def cyl(name,loc,r,h):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64,radius=r,depth=h,location=loc)
    return smooth(apply_transform(bpy.context.object))

def duplicate(o):
    q=o.copy();q.data=o.data.copy();bpy.context.collection.objects.link(q);return q

def clip(o,lower_y,upper_y,lower_z=0):
    return boolop(o,box("Clip bounds",(0,(lower_y+upper_y)/2,(lower_z+150)/2),(250,upper_y-lower_y,150-lower_z)),"INTERSECT")

def ring_for(y):
    ring=cyl("Eye collar",(0,y,RING_HEIGHT/2),RING_OUTER,RING_HEIGHT)
    return ring

def cut_ring_bore(o,y):
    # Extend the profile below the print bed and above the eye, without cutting
    # into the next body segment (its leading face is at least 4.8 mm aft).
    profile=[(-1,RING_PROFILE[0][1])]+RING_PROFILE+[(8.1,RING_PROFILE[-1][1])]
    return boolop(o,lathe("Eye bore",0,y,profile),"DIFFERENCE")

def pin_for(y):
    return lathe("Captive tapered pin",0,y,PIN_PROFILE)

def bridge_for(y):
    z=RING_HEIGHT+AXIAL
    return box("Upper pin bridge",(0,y-4.6,z+2.1),(6.2,10.5,4.2))

def add_peg(o,x,y,seat_z,seat_r,peg_r,peg_h):
    # Platform is fused into the shell; the peg is vertical and support-free.
    seat=cyl("Flat swivel seat",(x,y,seat_z-2.5),seat_r,5)
    o=boolop(o,seat,"UNION")
    peg=cyl("Pivot peg",(x,y,seat_z+peg_h/2-.25),peg_r,peg_h+.5)
    return boolop(o,peg,"UNION")

def translate(o,xyz):
    for v in o.data.vertices:v.co+=Vector(xyz)
    o.data.update()

def socket(o,r,depth):
    return boolop(o,cyl("Blind socket",(0,0,(depth-.5)/2),r,depth+.5),"DIFFERENCE")

def stripe_split(o,base,accent,body_z,width,tilt=0,centre_x=0,centre_y=0):
    # A solid oblique band, partitioned using identical operands.
    cutter=box("Colour band",(centre_x,centre_y,body_z),(300,300,width))
    for v in cutter.data.vertices:
        q=v.co-Vector((centre_x,centre_y,body_z))
        v.co=Matrix.Rotation(math.radians(tilt),4,"X")@q+Vector((centre_x,centre_y,body_z))
    accent_o=boolop(duplicate(o),cutter,"INTERSECT",False)
    base_o=boolop(o,cutter,"DIFFERENCE")
    return {base:base_o,accent:accent_o}

def colour_layer(solids,key,ob):
    for other in list(solids):
        if other!=key and solids[other] is not None:
            solids[other]=boolop(solids[other],ob,"DIFFERENCE",False)
    solids[key]=boolop(solids.get(key),ob,"UNION")

# A five-part curved envelope. Width and vertical height decay along a parabola.
# Body shell ends leave an 11.8 mm gap; the eye and flared pin occupy this gap.
body=[]
for i in range(len(JOINTS)+1):
    lo=P["front_y_mm"] if i==0 else JOINTS[i-1]+4.9
    hi=P["tail_y_mm"] if i==len(JOINTS) else JOINTS[i]-7.0
    centre=(lo+hi)/2
    t=i/len(JOINTS)
    radius=P["half_width_mm"]*(1-.67*t*t)
    height=P["body_height_mm"]*(1-.42*t*t)
    # Keep flat-bottom contact at every shell; keep clipped section faces rounded in profile.
    y_radius=(hi-lo)*(.79 if i not in (0,len(JOINTS)) else .69)
    shell=ell("Parabolic shell "+str(i+1),(0,centre,height*.39),(radius,y_radius,height*.65),seg=56,rings=32)
    shell=clip(shell,lo,hi)
    if i==len(JOINTS):
        tail=ell("Upswept tail",(0,hi-7,10),(radius*.68,10,6.8),rot=(33,0,0),seg=40,rings=24)
        tail=clip(tail,lo,hi)
        shell=boolop(shell,tail,"UNION")
    if i>0:
        joint=JOINTS[i-1]
        shell=boolop(shell,ring_for(joint),"UNION")
        shell=cut_ring_bore(shell,joint)
    if i<len(JOINTS):
        joint=JOINTS[i]
        shell=union([shell,pin_for(joint),bridge_for(joint)])
    if i==0:
        # Correctly seated head and two removable swing-out wing lugs.
        shell=add_peg(shell,0,P["head_y_mm"],P["head_seat_z_mm"],12,3.5,6)
        for s in (-1,1):
            # Sloping/rounded side lug reaches the body using a generous overlap.
            lug=ell("Wing seat support",(s*25,P["wing_y_mm"],7.6),(10,9,9.0),seg=40,rings=24)
            lug=clip(lug,lo,hi)
            shell=boolop(shell,lug,"UNION")
            shell=add_peg(shell,s*P["wing_x_mm"],P["wing_y_mm"],P["wing_seat_z_mm"],5.8,2.7,4.5)
    shell.name="Physical body link "+str(i+1)
    body.append(shell)

# Verify actual closed body meshes do not intersect across all four hinges during
# a limited side-to-side angular sweep. The flare/eye lock is verified analytically.
def bvh(o,mat=None):
    m=mat or Matrix.Identity(4)
    return BVHTree.FromPolygons([m@v.co for v in o.data.vertices],
             [tuple(p.vertices) for p in o.data.polygons],all_triangles=False,epsilon=0)
def rotation_about(y,degrees):
    return Matrix.Translation((0,y,0))@Matrix.Rotation(math.radians(degrees),4,"Z")@Matrix.Translation((0,-y,0))
checks=[]
for i,y in enumerate(JOINTS):
    a=bvh(body[i])
    results=[]
    for ang in [-ANGLE,-ANGLE/2,0,ANGLE/2,ANGLE]:
        collisions=len(a.overlap(bvh(body[i+1],rotation_about(y,ang))))
        results.append({"angle_deg":ang,"triangle_intersections":collisions})
    checks.append({"joint":i+1,"centre_y_mm":y,"radial_clearance_mm":CLEARANCE,
        "axial_clearance_mm":AXIAL,"pin_flare_radius_mm":4.0,"eye_throat_radius_mm":2.5+CLEARANCE,
        "retention_margin_mm":4.0-(2.5+CLEARANCE),"simulated_positions":results})
    print("Joint",i+1,results,flush=True)
    if any(v["triangle_intersections"] for v in results):raise ValueError("Joint sweep collision")
# Test the whole chain at neutral and maximum equal-angle curved poses.
pose_checks=[]
for angle in (-ANGLE,0,ANGLE):
    transforms=[Matrix.Identity(4)]
    for y in JOINTS:transforms.append(transforms[-1]@rotation_about(y,angle))
    trees=[bvh(o,m) for o,m in zip(body,transforms)]
    overlap=sum(len(a.overlap(b)) for i,a in enumerate(trees) for b in trees[i+1:])
    pose_checks.append({"angle_per_joint_deg":angle,"triangle_intersections":overlap})
    if overlap:raise ValueError("Body chain collides in curved pose")
print("Whole chain sweep",pose_checks,flush=True)

# Multicolour front, alternating tail shells.
print_objs=[] # (physical part name, colour, object)
for i,o in enumerate(body):
    if i==0:
        # Keep crest safely above the pin/eye geometry and away from the bed.
        regions=stripe_split(o,"navy","lime",17,4.2,6,centre_y=-32)
    else:
        regions={("lime" if i%2 else "navy"):o}
    for c,q in regions.items():
        if q is not None:print_objs.append(("body-"+str(i+1),c,q))

# Local head coordinate frame, flat socket-bearing base at z=0.
head=voxel_union([ell("Rounded head",(0,0,17.7),(19.5,19.5,21.0),seg=56,rings=32),
                   ell("Neck boss",(0,0,5),(11.8,11.8,7.8))],.48,4)
head=clip(head,-45,40)
head_col={"navy":head,"lime":None,"grey":None}
colour_layer(head_col,"grey",ell("Swimmer cheek patch",(0,-13.8,14.6),(15.2,8.6,12.7),seg=40,rings=24))
cap=ell("Lime cap",(0,.5,21.7),(20.5,20.0,20.9),seg=56,rings=32)
cap=boolop(cap,box("Cap brim cut",(0,0,-35),(100,100,115)),"DIFFERENCE") # z=22.5
rim=ell("Cap rim",(0,.2,23.2),(20.4,19.8,2.7),seg=56,rings=24)
cap=union([cap,rim])
colour_layer(head_col,"lime",cap)
bill=union([ell("Upper lime bill",(0,-21,10.9),(12.4,10.5,4.7),rot=(-5,0,0)),
            ell("Lower lime bill",(0,-20,7.4),(11.1,8.6,3.5),rot=(4,0,0))])
colour_layer(head_col,"lime",bill)
details=[ell("Goggle bridge",(0,-19,20.4),(4.3,3,1.7)),ell("Smile",(0,-29.6,9.1),(8,1.8,1.0))]
for s in (-1,1):
    details.extend([ell("Goggle frame",(s*8.2,-17.3,20.2),(8.0,4.9,6.9)),
                    ell("Goggle strap",(s*16.5,-7,20.2),(3.0,10,2.4),rot=(0,0,s*-12))])
colour_layer(head_col,"navy",union(details))
colour_layer(head_col,"lime",union([ell("Goggle ring",(s*8.2,-20.7,20.2),(6.9,3.1,5.7)) for s in (-1,1)]))
colour_layer(head_col,"grey",union([ell("Lens",(s*8.2,-22.4,20.2),(5.3,2.1,4.2)) for s in (-1,1)]))
colour_layer(head_col,"navy",union([ell("Pupil",(s*8.2-.4,-24.0,20.3),(2.65,1.65,3.4),seg=32,rings=20) for s in (-1,1)]))
colour_layer(head_col,"grey",union([ell("Pupil glint",(s*8.2-1.15,-25,21.5),(.9,.8,1.1),seg=24,rings=16) for s in (-1,1)]))
# Bold lettering adapted to the cap's surface with solid extrusion.
curve=bpy.data.curves.new("SwimTayka","FONT");curve.body="SwimTayka";curve.align_x="CENTER";curve.align_y="CENTER"
curve.size=4.8;curve.extrude=.65;curve.bevel_depth=.05;curve.bevel_resolution=1
for path in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]:
    if Path(path).exists():curve.font=bpy.data.fonts.load(path);break
txt=bpy.data.objects.new("Cap lettering",curve);bpy.context.collection.objects.link(txt)
active(txt);bpy.ops.object.convert(target="MESH");txt=bpy.context.object
for v in txt.data.vertices:
    x,y,d=v.co; z=30.6+y
    surface=.5-20*math.sqrt(max(.03,1-(x/20.5)**2-((z-21.7)/20.9)**2))
    v.co=(x,surface-d-.28,z)
txt.data.update();txt=voxel_union([txt],.13,1)
colour_layer(head_col,"navy",txt)
for c,o in head_col.items():
    if o is not None:
        o=socket(o,3.5+P["plug_clearance_mm"],6.7)
        if o is not None:print_objs.append(("head",c,o))
# Print wings flat, with a blind hole in each wing root. Fit onto the body's
# two vertical pegs so the wings can swing out and detach without forcing.
for side in (-1,1):
    root=ell("Wing root",(0,0,3.5),(5.6,6.5,6.0),seg=40,rings=24)
    shell=ell("Swept wing",(side*7.2,6.4,4.8),(11,15,7.2),rot=(6,0,side*-25),seg=48,rings=28)
    wing=voxel_union([root,shell],.35,3)
    # Trim protrusions towards the body, leaving room around the pivot.
    wing=boolop(wing,box("Wing inner trim",(side*48,0,30),(104,100,60)),"INTERSECT")
    wing=socket(wing,2.7+P["plug_clearance_mm"],5.1)
    regions=stripe_split(wing,"navy","lime",5.4,2.7,12)
    for c,o in regions.items():
        if o is not None:print_objs.append(("wing-left" if side==-1 else "wing-right",c,o))

# Preserve component identity for the native source; print layout places each
# plug-on part on the build plate outside the body chain. Render assembled after saving.
head_seat=(0,P["head_y_mm"],P["head_seat_z_mm"])
placements={"head":((64,-28,0),head_seat),
    "wing-left":((-57,25,0),(-P["wing_x_mm"],P["wing_y_mm"],P["wing_seat_z_mm"])),
    "wing-right":((58,35,0),(P["wing_x_mm"],P["wing_y_mm"],P["wing_seat_z_mm"]))}
for part,c,o in print_objs:
    if part in placements:translate(o,placements[part][0])
    o.name=part+" | "+c
    o.data.materials.clear();o.data.materials.append(MATS[c]);smooth(o)

# Clean and triangulate once, before exporting all formats.
def finish(o):
    active(o);bpy.ops.object.mode_set(mode="EDIT");bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=.00001);bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY",ngon_method="BEAUTY");bpy.ops.object.mode_set(mode="OBJECT")
    bm=bmesh.new();bm.from_mesh(o.data)
    dangling=[f for f in bm.faces if sum(len(e.link_faces)==1 for e in f.edges)==2
              and sum(len(e.link_faces)>2 for e in f.edges)==1]
    if dangling:
        bmesh.ops.delete(bm,geom=dangling,context="FACES")
        loose=[v for v in bm.verts if not v.link_faces]
        if loose:bmesh.ops.delete(bm,geom=loose,context="VERTS")
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.to_mesh(o.data);o.data.update()
    bm.free()
for _,_,o in print_objs:finish(o)

# Verify all eight separate physical components in the actual print layout.
from collections import defaultdict
physical=defaultdict(list)
for part,c,o in print_objs:physical[part].append(o)
layout_trees=[[bvh(o) for o in objs] for objs in physical.values()]
layout_intersections=sum(len(t.overlap(u)) for i,group in enumerate(layout_trees)
                         for other in layout_trees[i+1:] for t in group for u in other)
layout_bases={part:min(v.co.z for o in objs for v in o.data.vertices) for part,objs in physical.items()}
print("Print layout intersections",layout_intersections,"bases",layout_bases,flush=True)
if layout_intersections or any(abs(z)>.01 for z in layout_bases.values()):
    raise ValueError("Print layout has an overlap or a physical component off the bed")

# Export three aligned colour meshes; retain physical subparts in Blender.
colours=("navy","lime","grey")
def mesh_data(c):
    vertices=[];triangles=[]
    for part,key,o in print_objs:
        if key!=c:continue
        offset=len(vertices);vertices.extend(tuple(v.co) for v in o.data.vertices)
        o.data.calc_loop_triangles();triangles.extend(tuple(offset+i for i in t.vertices) for t in o.data.loop_triangles)
    return vertices,triangles
def save_stl(vertices,triangles,path):
    with path.open("wb") as f:
        f.write(b"Tayka Flex aligned print layout; mm".ljust(80,b"\0"));f.write(struct.pack("<I",len(triangles)))
        for t in triangles:
            a,b,c=[Vector(vertices[i]) for i in t];normal=(b-a).cross(c-a)
            if normal.length:normal.normalize()
            f.write(struct.pack("<12fH",*normal,*a,*b,*c,0))
meshes={c:mesh_data(c) for c in colours}
for c,(v,t) in meshes.items():
    save_stl(v,t,PARTS/(c+".stl"));print(c,len(v),len(t),flush=True)
# Standard core 3MF model. Parts share one coordinate frame, so the slicer
# must maintain print-in-place body alignment rather than auto-arrange meshes.
ns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
model=Element("model",{"xmlns":ns,"unit":"millimeter","xml:lang":"en-GB"})
res=SubElement(model,"resources")
m=SubElement(res,"basematerials",{"id":"1"})
for c in colours:SubElement(m,"base",{"name":c+" PETG","displaycolor":"#"+HEX[c]+"FF"})
for i,c in enumerate(colours,2):
    obj=SubElement(res,"object",{"id":str(i),"type":"model","name":c.upper(),"pid":"1","pindex":str(i-2)})
    mesh=SubElement(obj,"mesh");vs=SubElement(mesh,"vertices");ts=SubElement(mesh,"triangles")
    for v in meshes[c][0]:SubElement(vs,"vertex",dict(zip(("x","y","z"),[format(q,".9g") for q in v])))
    for t in meshes[c][1]:SubElement(ts,"triangle",dict(zip(("v1","v2","v3"),map(str,t))))
assembly=SubElement(res,"object",{"id":"5","type":"model","name":"Tayka Flex print layout"})
cs=SubElement(assembly,"components")
for i in (2,3,4):SubElement(cs,"component",{"objectid":str(i)})
SubElement(SubElement(model,"build"),"item",{"objectid":"5"})
with zipfile.ZipFile(OUT/"Tayka_Flex.3mf","w",zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml",'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    z.writestr("_rels/.rels",'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    z.writestr("3D/3dmodel.model",tostring(model,encoding="utf-8",xml_declaration=True))
# Save the native print-layout source; assembled preview moves the loose pieces.
bpy.context.scene.unit_settings.system="METRIC";bpy.context.scene.unit_settings.scale_length=.001
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Tayka_Flex.blend"))

# Check removable pivots at several angles using the actual exported meshes.
# Lift by 0.10 mm to exclude intentional seat-plane contact; the peg remains
# engaged nearly to full depth, and all other intersections are rejected.
base_trees=[bvh(o) for part,objs in physical.items() if part.startswith("body-") for o in objs]
plug_checks=[]
for part,(a,b) in placements.items():
    samples=[]
    for angle in (-15,-8,0,8,15):
        m=Matrix.Translation(Vector(b)+Vector((0,0,.10)))@Matrix.Rotation(math.radians(angle),4,"Z")@Matrix.Translation(-Vector(a))
        trees=[bvh(o,m) for o in physical[part]]
        collisions=sum(len(t.overlap(u)) for t in base_trees for u in trees)
        samples.append({"angle_deg":angle,"triangle_intersections":collisions})
    print("Plug-on pivot",part,samples,flush=True)
    if any(x["triangle_intersections"] for x in samples):raise ValueError("Removable pivot collides with body")
    plug_checks.append({"part":part,"seat_plane_test_lift_mm":.10,"simulated_positions":samples})
# Test plug-on pieces against each other at the neutral pose.
neutral_trees=[]
for part,(a,b) in placements.items():
    m=Matrix.Translation(Vector(b)-Vector(a))
    neutral_trees.append([bvh(o,m) for o in physical[part]])
if any(t.overlap(u) for i,group in enumerate(neutral_trees) for other in neutral_trees[i+1:] for t in group for u in other):
    raise ValueError("Removable pieces overlap in neutral pose")
for part,c,o in print_objs:
    if part in placements:
        a,b=placements[part];translate(o,Vector(b)-Vector(a))
allv=[v.co for _,_,o in print_objs for v in o.data.vertices]
assembled_dims=[max(v[k] for v in allv)-min(v[k] for v in allv) for k in range(3)]
report={"status":"passed","joint_count":len(JOINTS),"body_joints":checks,
    "whole_chain_poses":pose_checks,"removable_pivot_checks":plug_checks,
    "print_layout_intersections":layout_intersections,"print_layout_base_z_mm":layout_bases,"plug_clearance_mm":P["plug_clearance_mm"],
    "assembled_dimensions_mm":assembled_dims,"removable_parts":["head","wing-left","wing-right"],
    "scope":"Analytical pin and eye clearances and BVH triangle intersection tests at sampled body angles; removable pivot checks at sampled angles with a 0.10 mm seat lift; not slicer, strength, actual socket fit or physical print validation."}
(OUT/"joint-checks.json").write_text(json.dumps(report,indent=2)+"\n")
print("Assembled dimensions",assembled_dims,flush=True)

# Actual rendered mesh in neutral assembled pose.
floor_mat=material("Studio floor","E8E4DF")
bpy.ops.mesh.primitive_plane_add(size=1000,location=(0,0,-.2))
bpy.context.object.data.materials.append(floor_mat)
def aim(o,point):o.rotation_euler=(Vector(point)-o.location).to_track_quat("-Z","Y").to_euler()
def light(name,loc,power,size):
    d=bpy.data.lights.new(name,type="AREA");d.energy=power;d.shape="DISK";d.size=size
    o=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(o);o.location=loc;aim(o,(0,0,25))
light("Key",(100,-150,200),950000,125);light("Fill",(-130,-70,110),550000,100);light("Rim",(70,140,160),1100000,100)
camera=bpy.data.cameras.new("Preview");cam=bpy.data.objects.new("Preview",camera);bpy.context.collection.objects.link(cam)
cam.location=(165,-205,150);aim(cam,(0,0,37));camera.type="ORTHO";camera.ortho_scale=164
scene=bpy.context.scene;scene.camera=cam;scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=28
scene.cycles.use_denoising=False;scene.world.color=(.14,.14,.14)
scene.render.resolution_x=1000;scene.render.resolution_y=1000;scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG";scene.render.filepath=str(OUT/"Tayka_Flex_Preview.png")
scene.view_settings.view_transform="AgX";bpy.ops.render.render(write_still=True)

# A second render shows exactly what will be placed on the A1 print plate.
for part,c,o in print_objs:
    if part in placements:
        a,b=placements[part];translate(o,Vector(a)-Vector(b))
cam.location=(0,0,210);aim(cam,(0,0,0));camera.ortho_scale=190
scene.cycles.samples=18
scene.render.filepath=str(OUT/"Tayka_Flex_Print_Layout.png")
bpy.ops.render.render(write_still=True)
