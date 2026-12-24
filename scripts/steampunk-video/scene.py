"""Steampunk machinery, a seamless loop for a 2560x720 background.

    blender -b --factory-startup -P scene.py -- <out dir> <samples> <first> <last> [step]

The film in the repository: 40 samples, frames 0 to 312 (see encode.py). Needs
an NVIDIA card (OptiX) and takes about 12 minutes on an RTX 4070 Ti SUPER.
"""
import bpy, math, random, sys
out, samples, first, last, *rest = sys.argv[sys.argv.index('--')+1:]
samples, first, last = int(samples), int(first), int(last); step = int(rest[0]) if rest else 1
FRAMES = 288                      # 12 s at 24 fps
TAU = math.tau
random.seed(5)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
col = sc.collection

# ---- materials ---------------------------------------------------------------
def metal(name, base, dark, rough=(.28, .55), scale=3.0, bump=.12, metallic=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = next(x for x in n if x.type == 'BSDF_PRINCIPLED')
    co = n.new('ShaderNodeTexCoord')
    no = n.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value = scale; no.inputs['Detail'].default_value = 8
    fine = n.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = scale*9; fine.inputs['Detail'].default_value = 5
    l.new(co.outputs['Object'], no.inputs['Vector']); l.new(co.outputs['Object'], fine.inputs['Vector'])
    ramp = n.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = .36; ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = .62; ramp.color_ramp.elements[1].color = (*base, 1)
    l.new(no.outputs['Fac'] if 'Fac' in no.outputs else no.outputs[0], ramp.inputs['Fac'])
    l.new(ramp.outputs['Color'], b.inputs['Base Color'])
    mr = n.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = rough[1]; mr.inputs['To Max'].default_value = rough[0]
    l.new(no.outputs[0], mr.inputs['Value']); l.new(mr.outputs[0], b.inputs['Roughness'])
    bp = n.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; bp.inputs['Distance'].default_value = .03
    l.new(fine.outputs[0], bp.inputs['Height']); l.new(bp.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Metallic'].default_value = metallic
    return m
def glow(name, color, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(x for x in m.node_tree.nodes if x.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*color, 1); b.inputs['Emission Color'].default_value = (*color, 1)
    b.inputs['Emission Strength'].default_value = strength
    return m, b
BRASS = metal('brass', (.83, .52, .17), (.42, .22, .07))
COPPER = metal('copper', (.80, .33, .15), (.32, .12, .06))
BRONZE = metal('bronze', (.48, .27, .11), (.18, .10, .05), (.35, .6))
IRON = metal('iron', (.17, .15, .14), (.07, .05, .045), (.4, .7), 2)
STEEL = metal('steel', (.62, .58, .53), (.33, .28, .24), (.22, .45))
WALL = metal('wall', (.085, .06, .048), (.035, .022, .018), (.5, .8), 1.1, .35)
FACE = metal('face', (.80, .69, .48), (.60, .47, .28), (.6, .8), 1.5, .02, 0)
INK = metal('ink', (.03, .02, .015), (.02, .015, .01), (.6, .8), 2, 0, 0)

# ---- geometry ------------------------------------------------------------------
def curve2d(name, loops, depth, bevel, mat, loc):
    c = bpy.data.curves.new(name, 'CURVE'); c.dimensions = '2D'; c.fill_mode = 'BOTH'
    c.extrude = depth/2; c.bevel_depth = bevel; c.bevel_resolution = 2; c.offset = -bevel
    for pts in loops:
        s = c.splines.new('POLY'); s.points.add(len(pts)-1); s.use_cyclic_u = True
        for p, q in zip(s.points, pts): p.co = (q[0], q[1], 0, 1)
    o = bpy.data.objects.new(name, c); o.location = loc; c.materials.append(mat); col.objects.link(o); return o
def ring(r, n=72): return [(r*math.cos(TAU*i/n), r*math.sin(TAU*i/n)) for i in range(n)]
def add(op, mat, parent=None, **k):
    op(**k); o = bpy.context.object; o.data.materials.append(mat)
    if o.type == 'MESH': o.data.shade_smooth()
    if parent: o.parent = parent
    return o
def cyl(r, d, loc, mat, parent=None, rot=(0,0,0), v=48, bevel=.03):
    o = add(bpy.ops.mesh.primitive_cylinder_add, mat, parent, radius=r, depth=d, location=loc, rotation=rot, vertices=v)
    b = o.modifiers.new('b', 'BEVEL'); b.width = bevel; b.segments = 2; b.limit_method = 'ANGLE'; b.harden_normals = False
    return o
def torus(R, r, loc, mat, parent=None, rot=(0,0,0)):
    return add(bpy.ops.mesh.primitive_torus_add, mat, parent, major_radius=R, minor_radius=r, location=loc, rotation=rot, major_segments=96, minor_segments=16)
def bolt(r, loc, mat, parent=None):
    return add(bpy.ops.mesh.primitive_uv_sphere_add, mat, parent, radius=r, location=loc, segments=14, ring_count=8, scale=(1,1,.6))

spin = []      # (object, start angle, turns per loop)
def gear(N, S, m, loc, phase, travel, mat, hub=STEEL, thick=.22):
    """N teeth, S spokes; `travel` teeth pass per loop. The gear looks the same
    after N/S teeth, so the loop closes when travel is a multiple of that."""
    assert travel*S % N == 0, (N, S, travel)
    r = m*N/2; ro, ri = r+m*.92, r-m*1.12; pts = []
    for k in range(N):
        a = TAU*k/N; p = TAU/N
        for f, rad in ((-.36, ri), (-.25, r), (-.125, ro), (.125, ro), (.25, r), (.36, ri)):
            pts.append((rad*math.cos(a+f*p), rad*math.sin(a+f*p)))
    loops = [pts]
    hubr = max(.16, r*.24); rim = ri-max(.13, r*.13)
    if rim-hubr > .22:
        web = max(.10, r*.085)                       # half width of a spoke
        for s in range(S):
            a0, a1 = TAU*s/S, TAU*(s+1)/S; w = []
            for rad, rev in ((rim, 0), (hubr+.06, 1)):
                d = math.asin(min(.95, web/rad)); lo, hi = a0+d, a1-d
                if hi <= lo: hi = lo+.01
                arc = [(rad*math.cos(lo+(hi-lo)*i/14), rad*math.sin(lo+(hi-lo)*i/14)) for i in range(15)]
                w += arc[::-1] if rev else arc
            loops.append(w)
    o = curve2d('gear', loops, thick, .022, mat, loc)
    cyl(hubr*.95, thick+.16, (0,0,0), mat, o); cyl(hubr*.5, thick+.3, (0,0,0), hub, o, v=6)
    if r > .9:
        torus(rim+(ri-rim)*.45, .03, (0,0,thick/2+.02), mat, o)
        for s in range(S): 
            a = TAU*s/S; bolt(.055, (hubr*.74*math.cos(a), hubr*.74*math.sin(a), thick/2+.09), hub, o)
            bolt(.05, ((rim+.1)*math.cos(a), (rim+.1)*math.sin(a), thick/2+.02), hub, o)
    spin.append((o, phase, travel/N)); return o
def train(x, y, z, m, travel, sign, chain, phase=0.0):
    """chain: (N, S, material, angle to the previous one in degrees)."""
    prev = None
    for N, S, mat, deg in chain:
        if prev:
            pN, px, py, pa = prev; f = math.radians(deg); d = m*(pN+N)/2
            x, y = px+d*math.cos(f), py+d*math.sin(f)
            phase = f+math.pi-TAU/N*(.5-(f-pa)*pN/TAU); sign = -sign
        gear(N, S, m, (x, y, z), phase, travel*sign, mat)
        prev = (N, x, y, phase)

# wall: plates, seams, rivets
wall = add(bpy.ops.mesh.primitive_plane_add, WALL, size=1, location=(0,0,-.4)); wall.scale = (34, 12, 1)
for i in range(-5, 6):
    for j in (-1, 0, 1):
        x, y = i*3.0+(1.5 if j else 0), j*2.9
        p = add(bpy.ops.mesh.primitive_cube_add, WALL, size=1, location=(x, y, -.32)); p.scale = (2.9, 2.8, .12)
        b = p.modifiers.new('b', 'BEVEL'); b.width = .03; b.segments = 2
        for u in range(-3, 4):
            for v in (-1.28, 1.28): bolt(.05, (x+u*.44, y+v, -.25), IRON)

# big slow wheels at the back
train(-9.7, 1.0, .0, .2, 12, 1, [(36,6,IRON,0),(24,6,BRONZE,-28),(36,6,IRON,24),(24,6,BRONZE,-32),(36,6,IRON,22),(24,6,BRONZE,-20)])
# the bright trains in front of them
train(-11.3, -1.7, .55, .125, 12, -1, [(24,6,BRASS,0),(36,6,COPPER,22),(16,4,BRASS,-38),(24,6,BRASS,28)])
train(-2.6, 1.95, .6, .125, 12, 1, [(18,6,COPPER,0),(36,6,BRASS,-42),(12,4,STEEL,12),(24,6,COPPER,50)])
train(6.6, -1.9, .55, .125, 12, -1, [(24,6,BRASS,0),(12,4,STEEL,66),(36,6,COPPER,14),(24,6,BRASS,-35),(16,4,BRONZE,55)])
train(-6.9, 2.6, .6, .1, 12, -1, [(16,4,BRASS,0),(24,6,BRONZE,8),(12,4,COPPER,-60)])
train(4.2, 2.75, .3, .1, 12, 1, [(24,6,BRASS,0),(16,4,COPPER,-15),(12,4,STEEL,-70)])

# pipes
def pipe(pts, r, mat, flanges=()):
    c = bpy.data.curves.new('pipe', 'CURVE'); c.dimensions = '3D'; c.bevel_depth = r; c.bevel_resolution = 8
    s = c.splines.new('POLY'); s.points.add(len(pts)-1)
    for p, q in zip(s.points, pts): p.co = (*q, 1)
    o = bpy.data.objects.new('pipe', c); c.materials.append(mat); col.objects.link(o); c.splines[0].use_smooth = True
    for x, y, z, vert in flanges:
        rot = (math.pi/2, 0, 0) if vert else (0, math.pi/2, 0)
        cyl(r*1.45, .2, (x, y, z), BRASS, None, rot); 
        for k in range(8):
            a = TAU*k/8; q = (r*1.25*math.cos(a), r*1.25*math.sin(a))
            bolt(.035, (x+(q[0] if vert else .1), y+(.1 if vert else q[0]), z+q[1]), STEEL)
def bend(ax, ay, bx, by, z, r=.35, n=10):
    """A pipe corner from horizontal at (ax,ay) into vertical at (bx,by)."""
    sx, sy = math.copysign(1, bx-ax), math.copysign(1, by-ay); cx, cy = bx-sx*r, ay+sy*r
    return [(cx+sx*r*math.sin(t*math.pi/2/n), cy-sy*r*math.cos(t*math.pi/2/n), z) for t in range(n+1)]
pipe([(-14,-3.2,.95),(14,-3.2,.95)], .17, COPPER, [(x,-3.2,.95,False) for x in (-9.2,-4.4,.6,5.2,10.2)])
pipe([(-14,3.3,.95),(-5.2,3.3,.95)]+bend(-5.2,3.3,-4.5,1,.95)+[(-4.5,-3.2,.95)], .13, BRASS, [(-8.6,3.3,.95,False),(-4.5,1.9,.95,True),(-4.5,-1.6,.95,True)])
pipe([(14,3.25,.95),(3.4,3.25,.95)]+bend(3.4,3.25,2.7,1,.95)+[(2.7,-3.2,.95)], .13, COPPER, [(8.9,3.25,.95,False),(2.7,1.3,.95,True),(2.7,-1.9,.95,True)])

# pressure gauges
needles = []
def gauge(x, y, r, base, swing, k):
    z = .95
    cyl(r, .3, (x, y, z), BRASS, bevel=.05); torus(r*.96, r*.1, (x, y, z+.15), BRASS); cyl(r*.88, .32, (x, y, z), FACE, bevel=.005)
    for i in range(21):
        a = math.radians(225-270*i/20); big = i % 5 == 0; L = r*(.2 if big else .1)
        t = add(bpy.ops.mesh.primitive_cube_add, INK, size=1, location=(x+(r*.8-L/2)*math.cos(a), y+(r*.8-L/2)*math.sin(a), z+.165), rotation=(0,0,a))
        t.scale = (L, r*(.035 if big else .02), .01)
    e = bpy.data.objects.new('needle', None); e.location = (x, y, z+.19); col.objects.link(e)
    curve2d('hand', [[(-r*.18,-r*.035),(r*.7,-r*.008),(r*.7,r*.008),(-r*.18,r*.035)]], .015, .002, metal('red', (.5,.05,.02), (.3,.03,.02), (.4,.6), 2, 0, 0), (0,0,0)).parent = e
    cyl(r*.09, .06, (0,0,0), BRASS, e, bevel=.01); needles.append((e, base, swing, k))
    cyl(.1, .9, (x, y-r-.3, .8), COPPER, None, (math.pi/2,0,0))
gauge(-8.0, -1.95, .74, 40, 32, (1,3)); gauge(-.15, -2.05, .82, 95, 26, (2,5)); gauge(11.4, 1.95, .8, 20, 38, (1,4)); gauge(1.35, 2.35, .56, 120, 20, (3,4))

# a steam engine: flywheel, rod, piston
FX, FY, CR = -.9, -.35, .55
wheel = curve2d('fly', [ring(1.18), ring(.98)], .2, .03, BRONZE, (FX, FY, 1.0))
for s in range(5):
    a = TAU*s/5; q = add(bpy.ops.mesh.primitive_cube_add, BRONZE, wheel, size=1, location=(.52*math.cos(a), .52*math.sin(a), 0), rotation=(0,0,a)); q.scale = (.98, .11, .1)
cyl(.2, .4, (0,0,0), BRASS, wheel); cyl(.1, .5, (CR, 0, .1), STEEL, wheel)
rod = add(bpy.ops.mesh.primitive_cube_add, STEEL, size=1); rod.scale = (2.3, .13, .07)
head = add(bpy.ops.mesh.primitive_cube_add, BRASS, size=1); head.scale = (.34, .42, .22)
pist = cyl(.075, 1.9, (0,0,0), STEEL, None, (0, math.pi/2, 0))
cyl(.42, 1.3, (4.75, FY, 1.2), COPPER, None, (0, math.pi/2, 0), bevel=.06)
for x in (4.12, 4.75, 5.38): cyl(.49, .13, (x, FY, 1.2), BRASS, None, (0, math.pi/2, 0))
for dy in (-.3, .3): 
    g = cyl(.045, 2.4, (2.9, FY+dy, 1.2), STEEL, None, (0, math.pi/2, 0))

# filament lamps
lamps = []
for i, (x, y) in enumerate(((-12.2, 2.0), (-5.6, -.55), (3.55, 1.1), (8.0, 2.35), (12.2, -2.35))):
    m, b = glow(f'lamp{i}', (1, .42, .10), 9)
    o = add(bpy.ops.mesh.primitive_uv_sphere_add, m, radius=.13, location=(x, y, 1.05), segments=24, ring_count=12); o.scale = (1, 1.35, 1)
    cyl(.13, .22, (x, y-.24, 1.05), BRASS, None, (math.pi/2,0,0)); torus(.24, .025, (x, y, 1.05), BRASS); torus(.24, .025, (x, y, 1.05), BRASS, None, (0, math.pi/2, 0))
    L = bpy.data.lights.new(f'l{i}', 'POINT'); L.color = (1, .45, .14); L.shadow_soft_size = .15
    lo = bpy.data.objects.new(f'l{i}', L); lo.location = (x, y, 1.75); col.objects.link(lo); lamps.append((b, L, i))

# light and camera
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; nt = w.node_tree
bg = next(n for n in nt.nodes if n.type == 'BACKGROUND'); no = nt.nodes.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value = 2.2
rp = nt.nodes.new('ShaderNodeValToRGB'); rp.color_ramp.elements[0].position = .42; rp.color_ramp.elements[0].color = (.012,.008,.007,1)
rp.color_ramp.elements[1].position = .66; rp.color_ramp.elements[1].color = (.75,.42,.20,1)
nt.links.new(no.outputs[0], rp.inputs[0]); nt.links.new(rp.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = .55
def area(loc, size, power, color, target=(0,0,0)):
    from mathutils import Vector
    L = bpy.data.lights.new('a', 'AREA'); L.shape = 'RECTANGLE'; L.size, L.size_y = size; L.energy = power; L.color = color
    o = bpy.data.objects.new('a', L); o.location = loc; o.rotation_euler = (Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_euler(); col.objects.link(o)
area((-9, 7, 7), (9, 2), 620, (1, .74, .46), (-6, 0, 0)); area((8, 7, 6), (9, 2), 520, (1, .66, .38), (6, 0, 0)); area((0, -8, 5), (16, 1.5), 170, (.55, .66, .85), (0, 0, 0))
cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); co.location = (0,0,30); cam.lens = 36*30/25.6; cam.clip_end = 100; col.objects.link(co); sc.camera = co

r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 2560, 720; r.use_persistent_data = True
r.image_settings.file_format = 'PNG'
prefs = bpy.context.preferences.addons['cycles'].preferences; prefs.compute_device_type = 'OPTIX'; prefs.get_devices()
for d in prefs.devices: d.use = d.type == 'OPTIX'
c = sc.cycles; c.device = 'GPU'; c.samples = samples; c.use_denoising = True; c.denoiser = 'OPTIX'; c.max_bounces = 4; c.seed = 1; c.use_animated_seed = False
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = -.1

for f in range(first, last, step):
    t = f/FRAMES
    for o, p, turns in spin: o.rotation_euler.z = p+TAU*turns*t
    for o, base, sw, (a, b) in needles:
        o.rotation_euler.z = math.radians(base+sw*(.7*math.sin(TAU*a*t)+.3*math.sin(TAU*b*t+1)))
    a = -TAU*4*t; wheel.rotation_euler.z = a
    px, py = FX+CR*math.cos(a), FY+CR*math.sin(a); hx = px+math.sqrt(2.3**2-(py-FY)**2)
    rod.location = ((px+hx)/2, (py+FY)/2, 1.32); rod.rotation_euler.z = math.atan2(FY-py, hx-px)
    head.location = (hx, FY, 1.2); pist.location = (hx+1.0, FY, 1.2)
    for b, L, i in lamps:
        k = 1+.10*math.sin(TAU*(3+i)*t+i)+.06*math.sin(TAU*(11+2*i)*t+2*i)
        b.inputs['Emission Strength'].default_value = 9*k; L.energy = 26*k
    r.filepath = f'{out}/{f:04d}.png'; bpy.ops.render.render(write_still=True)
