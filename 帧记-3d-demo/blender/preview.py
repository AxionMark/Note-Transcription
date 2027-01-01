"""Blender 5.3. Render a six-second optical push into the real workbench."""
from pathlib import Path
from math import sin, cos, pi, exp, sqrt
from mathutils import Vector
import bpy
import random

root=Path(__file__).resolve().parents[1]
out=root/'preview'
out.mkdir(exist_ok=True)
random.seed(16)
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.render.engine='CYCLES'
p=bpy.context.preferences.addons['cycles'].preferences
p.compute_device_type='OPTIX'
p.refresh_devices()
for d in p.devices:
    d.use=d.type=='OPTIX'
assert any(d.use for d in p.devices)
s.cycles.device='GPU'
s.cycles.samples=20
s.cycles.use_denoising=True
s.cycles.denoiser='OPTIX'
s.cycles.max_bounces=4
s.cycles.diffuse_bounces=2
s.cycles.glossy_bounces=3
s.cycles.sample_clamp_indirect=3
s.cycles.use_adaptive_sampling=False
s.render.use_persistent_data=True
s.render.resolution_x,s.render.resolution_y=1920,1080
s.render.resolution_percentage=100
s.render.fps=30
s.frame_start,s.frame_end=1,180
s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGB'
s.render.image_settings.compression=8
s.render.filepath=str(out/'drift'/'room_')
s.view_settings.view_transform='AgX'
s.view_settings.look='AgX - Medium High Contrast'
s.world=bpy.data.worlds.new('After blue hour')
s.world.color=(.014,.018,.042)

def mat(name,color,metal=0,rough=.35,texture=None,light=0):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    nodes=m.node_tree.nodes
    link=m.node_tree.links.new
    b=nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value=(*color,1)
    b.inputs['Metallic'].default_value=metal
    b.inputs['Roughness'].default_value=rough
    if light:
        b.inputs['Emission Color'].default_value=(*color,1)
        b.inputs['Emission Strength'].default_value=light
    if texture:
        stretch,depth,spread=texture
        co=nodes.new('ShaderNodeTexCoord')
        scale=nodes.new('ShaderNodeVectorMath')
        scale.operation='MULTIPLY'
        scale.inputs[1].default_value=stretch
        noise=nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value=1
        noise.inputs['Detail'].default_value=3
        noise.inputs['Roughness'].default_value=.63
        link(co.outputs['Object'],scale.inputs[0])
        link(scale.outputs[0],noise.inputs[0])
        ramp=nodes.new('ShaderNodeValToRGB')
        ramp.label='Roughness map'
        for stop,pos,v in zip(ramp.color_ramp.elements,[.23,.77],[rough-spread,rough+spread]):
            stop.position=pos
            stop.color=(v,v,v,1)
        link(noise.outputs['Fac'],ramp.inputs['Fac'])
        link(ramp.outputs[0],b.inputs['Roughness'])
        bump=nodes.new('ShaderNodeBump')
        bump.label='Micro normal'
        bump.inputs['Distance'].default_value=depth
        bump.inputs['Strength'].default_value=.26
        link(noise.outputs['Fac'],bump.inputs['Height'])
        link(bump.outputs['Normal'],b.inputs['Normal'])
        for nd,x,y in [(co,-1120,0),(scale,-910,0),(noise,-710,0),(ramp,-460,220),(bump,-420,-80)]:
            nd.location=(x,y)
    return m

def finish(o,name,m,r=0):
    o.name=name
    o.data.materials.append(m)
    if r:
        mod=o.modifiers.new('Edge break','BEVEL')
        mod.width=r
        mod.segments=5
        o.modifiers.new('Planar faces','WEIGHTED_NORMAL')
    return o

def box(name,loc,dim,m,r=.015,rot=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    o=bpy.context.object
    o.dimensions=dim
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.rotation_euler=rot
    return finish(o,name,m,r)

def disk(name,loc,r,h,m,b=.015):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96,radius=r,depth=h,location=loc)
    return finish(bpy.context.object,name,m,b)

def ball(name,loc,scale,m,segments=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments,ring_count=segments*2//3,location=loc)
    o=bpy.context.object
    o.scale=scale
    for f in o.data.polygons:f.use_smooth=True
    return finish(o,name,m)

def tube(name,pts,r,m):
    c=bpy.data.curves.new(name,'CURVE')
    c.dimensions='3D'
    c.bevel_depth=r
    c.bevel_resolution=4
    sp=c.splines.new('POLY')
    sp.points.add(len(pts)-1)
    for pt,xyz in zip(sp.points,pts):pt.co=(*xyz,1)
    o=bpy.data.objects.new(name,c)
    s.collection.objects.link(o)
    return finish(o,name,m)

def area(name,loc,target,power,color,w,h):
    data=bpy.data.lights.new(name,'AREA')
    data.energy=power
    data.color=color
    data.shape='RECTANGLE'
    data.size=w
    data.size_y=h
    o=bpy.data.objects.new(name,data)
    s.collection.objects.link(o)
    o.location=loc
    o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
    return o

brush=((2,105,105),.0014,.105)
fine=((95,95,95),.002,.08)
metal=mat('Brushed titanium',(.32,.37,.49),.86,.28,brush)
black=mat('Graphite anodized',(.033,.039,.065),.74,.26,brush)
gold=mat('Champagne brass',(.83,.43,.14),.88,.21,brush)
ink=mat('Ink',(.006,.008,.016),.16,.33)
ivory=mat('Ivory ceramic',(.62,.56,.47),.07,.24,fine)
indigo=mat('Midnight ceramic',(.036,.054,.14),.15,.22,fine)
desk=mat('Smoked ash • satin lacquer',(.042,.032,.06),.29,.232,((1.1,50,12),.009,.12))
wall=mat('Indigo plaster',(.123,.117,.23),0,.74,((16,16,16),.014,.09))
oak=mat('Fluted timber',(.135,.079,.062),.03,.44,((52,60,1.3),.007,.14))
opal=mat('Opal glass',(.98,.48,.175),0,.26,light=2.3)
sky=mat('Dusk',(.12,.22,.57),0,.6,light=.39)
mist=mat('Porcelain blue',(.32,.43,.69),.23,.33,fine)
blue=mat('Lapis',(.067,.17,.55),.32,.31,fine)
apricot=mat('Amber enamel',(.91,.18,.04),.28,.25)
leaf=mat('Rubber tree',(.021,.116,.077),0,.31,fine)
paper=mat('Paper',(.65,.55,.44),0,.72,fine)

box('Writing desk',(0,-.8,-.165),(15,7.6,.33),desk,.105)
box('Rear wall',(3.7,4.2,3),(15,.22,14),wall)
for i in range(38):
    box('Wall flutes',(3.5+i*.207,3.98,3),(.143,.24,13),oak,.035)
box('Window',(-8.95,4.64,3),(10.4,.15,12),sky)
for x in [-10,-7,-3.84]:
    box('Mullion',(x,4,3),(.13,.25,12),black)
for i in range(42):
    box('Venetian blind',(-8.9,3.8,-1+i*.265),(10.3,.24,.055),metal,.012,(-.61,0,0))
for x in [-8.9,-6,-4.32]:
    box('Ladder cord',(x,3.65,3),(.018,.012,10),ink,0)
box('Sill',(-8.72,3.76,.49),(10,.88,.15),black,.04)

# Machined panel, with a thin separate cover glass.
box('Monitor foot',(0,.72,.066),(2.34,1.22,.13),metal,.062)
box('Stand',(0,.92,1.15),(.68,.27,2.18),metal,.11)
box('Display case',(0,.62,2.53),(6.22,.255,3.58),metal,.122)
box('Black glass',(0,.49,2.53),(6.163,.098,3.516),ink,.047)
display=mat('Calibrated LCD',(.003,.004,.009),0,.22)
bs=display.node_tree.nodes['Principled BSDF']
bs.inputs['Specular IOR Level'].default_value=.16
tex=display.node_tree.nodes.new('ShaderNodeTexImage')
tex.location=(-520,140)
tex.image=bpy.data.images.load(str(root/'assets/ui/ui0001.png'))
tex.image.source='SEQUENCE'
tex.image_user.frame_duration=180
tex.image_user.frame_start=1
tex.image_user.use_auto_refresh=True
display.node_tree.links.new(tex.outputs['Color'],bs.inputs['Emission Color'])
bs.inputs['Emission Strength'].default_value=1.44
bpy.ops.mesh.primitive_plane_add(size=2,location=(0,.439,2.53),rotation=(pi/2,0,0))
panel=finish(bpy.context.object,'FrameNote / workbench',display)
panel.scale=(3,1.6875,1)
disk('Stand pivot',(0,.91,.2),.415,.14,black,.03)

# Turned brass and opaline mushroom lamp.
lx,ly=4.47,.85
disk('Lamp base',(lx,ly,.09),.666,.18,black,.075)
disk('Brass trim',(lx,ly,.172),.59,.046,gold)
disk('Lamp neck',(lx,ly,1.06),.099,1.76,gold)
disk('Collar',(lx,ly,.36),.178,.375,black,.042)
disk('Diffuser',(lx,ly,1.92),.842,.145,opal,.065)
verts=[]; faces=[]
for j in range(33):
    a=j*pi/64
    for i in range(128):
        b=2*pi*i/128
        verts.append((lx+.927*cos(a)*sin(b),ly+.927*cos(a)*cos(b),1.94+.72*sin(a)))
        if j:
            k=(j-1)*128+i
            n=(j-1)*128+(i+1)%128
            faces.append((k,k+128,n+128,n))
me=bpy.data.meshes.new('Dome')
me.from_pydata(verts,[],faces)
for f in me.polygons:f.use_smooth=True
shade=bpy.data.objects.new('Spun shade',me)
s.collection.objects.link(shade)
finish(shade,'Mushroom',ivory)
disk('Hem',(lx,ly,1.96),.93,.046,gold)
disk('Finial',(lx,ly,2.67),.076,.046,gold)
area('Tungsten pool',(lx,ly,1.81),(lx-.37,ly-.34,0),138,(1,.4,.14),1.13,1.13)
area('Practical spill',(lx,.71,2.02),(lx,4,1.35),95,(1,.32,.095),1.45,1.12)
area('Cool window',(-6.5,1.4,5.1),(0,-1,.1),595,(.29,.49,1),2.1,4.8)
area('Violet bounce',(-.4,2.1,1.5),(-1,4.15,3.25),295,(.39,.17,1),4.3,.84)
area('Soft return',(4,-4.1,6.8),(1,0,1.6),238,(1,.61,.41),3.7,1.5)
area('Skylight',(-2,-3.4,6.6),(-1,0,1.6),118,(.41,.57,1),3.4,2.2)
area('LCD bounce',(0,.411,2.55),(0,-2,0),42,(.55,.68,1),5.7,2.95)

area('Cold strip',(-3.5,-.05,1.48),(-1,-.48,.3),17,(.38,.67,1),.18,1.32)
area('Warm strip',(3.14,.36,1.1),(1,-.48,.36),18,(1,.48,.19),.16,1.65)
# Layered folios, stoneware and branches by the window.
for i,(dx,dy,m,angle) in enumerate([(1.92,1.43,indigo,-.12),(1.78,1.31,mist,.085),(1.62,1.22,ink,-.04)]):
    z=.118+i*.236
    box('Page block',(-4.42,.09,z),(dx-.06,dy-.054,.19),paper,.012,(0,0,angle))
    for h in [-.104,.104]:
        box('Linen cover',(-4.42,.09,z+h),(dx,dy,.027),m,.01,(0,0,angle))
    box('Spine',(-4.42+dy/2*sin(angle),.09-dy/2*cos(angle),z),(dx,.058,.232),m,.026,(0,0,angle))
    for x in [-.63,-.58,.57]:
        box('Foil',(-4.42+x*cos(angle)+(dy/2+.03)*sin(angle),.09+x*sin(angle)-(dy/2+.03)*cos(angle),z),(.015,.006,.178),gold,0,(0,0,angle))
vx,vy=-4.5,.1
ball('Vase',(vx,vy,1.155),(.5,.5,.5),indigo)
disk('Lip',(vx,vy,1.63),.19,.285,indigo,.035)
disk('Mouth',(vx,vy,1.767),.15,.016,ink,.006)
for j in range(10):
    a=j*2.4
    h=random.uniform(.7,1.95)
    bend=random.uniform(.31,1.17)
    def stem(t):
        return (vx+bend*cos(a)*t**1.5,vy+bend*sin(a)*t**1.5,1.73+h*(t-.21*t*t))
    tube('Stem',[stem(i/24) for i in range(25)],.012,leaf)
    for i in range(4):
        t=.4+i*.2
        u=a+(-1)**i*.94
        loc=Vector(stem(t))+Vector((.21*cos(u),.21*sin(u),.122))
        ball('Leaf',loc,(.31,.119,.024),leaf).rotation_euler=(random.uniform(-.75,.75),-.52,u)
# Keyboard.
box('Keyboard chassis',(-.4,-2.14,.097),(3.63,1.35,.185),metal,.084)
box('Switch plate',(-.4,-2.14,.176),(3.55,1.285,.074),ink,.037)
labels=['ESC 1 2 3 4 5 6 7 8 9 0 - + DEL','TAB Q W E R T Y U I O P [ ]', 'CAP A S D F G H J K L : " ENT','SHIFT Z X C V B N M , . / UP','CTRL OPT ALT _ CMD FN < V >']
for j,row in enumerate(labels):
    words=row.split()
    sizes=[1]*len(words)
    if j==4:sizes[3]=6
    else:
        sizes[0]+=(14-len(words))*.5
        sizes[-1]+=(14-len(words))*.5
    x=-2.08
    for i,(label,w) in enumerate(zip(words,sizes)):
        x+=w*.12
        y=-1.66-j*.24
        cap=mist if 0<i<len(words)-1 and j<4 else indigo
        if label=='ESC':cap=apricot
        if label=='ENT':cap=blue
        if label=='_':cap=ivory
        box('Key '+label,(x,y,.26),(w*.24-.021,.216,.147),cap,.035)
        if label!='_':
            c=bpy.data.curves.new('Legend','FONT')
            c.body=label;c.size=.077 if len(label)==1 else .043
            c.align_x='CENTER';c.align_y='CENTER'
            o=bpy.data.objects.new(label,c)
            s.collection.objects.link(o)
            o.location=(x,y,.334)
            c.materials.append(ink if cap==mist else paper)
        x+=w*.12
ball('Mouse',(2.33,-2.07,.126),(.345,.565,.235),metal)
ball('Scroll',(2.33,-1.85,.34),(.036,.103,.057),black)
tube('Split',[(2.33,-2.07+.56*sin(t*.06),.127+.235*cos(t*.06)) for t in range(26)],.008,ink)
# Low cup, dark coffee and matching saucer.
cx,cy=3.98,-1.47
disk('Saucer',(cx,cy,.048),.611,.095,indigo,.042)
disk('Espresso cup',(cx,cy,.445),.405,.71,ivory,.072)
disk('Coffee',(cx,cy,.795),.351,.014,ink,.005)
bpy.ops.mesh.primitive_torus_add(major_radius=.374,minor_radius=.03,major_segments=96,location=(cx,cy,.793))
finish(bpy.context.object,'Cup rim',ivory)
bpy.ops.mesh.primitive_torus_add(major_radius=.188,minor_radius=.052,major_segments=64,location=(cx+.428,cy,.467),rotation=(pi/2,0,0))
finish(bpy.context.object,'Ear',ivory)

# Travelling playhead and a bank of spring-loaded metal pins.
box('Sound rail',(0,-.485,.079),(5.14,.49,.158),black,.068)
box('Rail inlay',(0,-.733,.084),(4.9,.012,.021),gold,.004)
ball_r, bevel, width = .119, .022, .049
pins=[]
for i in range(69):
    x=(i-34)*.071
    pin=box('Wave pin',(x,-.48,.21),(width,.137,.52),metal if i%5 else mist,bevel)
    pin.modifiers['Edge break'].segments=10
    pins.append(pin)
play=ball('Amber scrubber',(0,-.48,.55),(ball_r,)*3,gold,144)
halo=mat('Playhead ring',(.94,.31,.073),.52,.23,light=1.32)
bpy.ops.mesh.primitive_torus_add(major_radius=1.008,minor_radius=.045,major_segments=64,location=(0,0,0),rotation=(pi/2,0,0))
band=finish(bpy.context.object,'Index band',halo)
band.parent=play

camdata=bpy.data.cameras.new('Dolly')
cam=bpy.data.objects.new('Dolly',camdata)
s.collection.objects.link(cam)
s.camera=cam
camdata.dof.use_dof=True
camdata.dof.aperture_blades=9
camdata.lens=48
def ease(t):
    t=min(1,max(t,0))
    return t*t*(3-2*t)

def swell(f):
    t=f/30
    px=-2.33+4.49*ease((f+14)/131)+.042*sin(3.2*t+.45)
    tops=[]
    contact=0
    for pin in pins:
        x=pin.location.x
        phase=3.92*x+2.36*t+.35
        top=(.36+.095*sin(phase)+.022*sin(2*phase-.9)+.027*sin(6.7*x-2.2*t)
             +.067*exp(-((abs(x-px)-(f-118)*.058)/.42)**2))
        tops.append(top)
        # Expand the rounded cap by the sphere radius to get the supported centre.
        dx=max(0,abs(px-x)-(width/2-bevel))
        if dx < ball_r+bevel:
            contact=max(contact,top-bevel+sqrt((ball_r+bevel)**2-dx**2))
    return px,tops,contact

waves={f:swell(f) for f in range(-1,183)}
for f in range(1,181):
    px,tops,contact=waves[f]
    # Let the caps under the load move with the smoothed centre at each handoff.
    pz=sum(w*waves[f+j][2] for j,w in enumerate((1,4,6,4,1),-2))/16
    for pin,top in zip(pins,tops):
        influence=1-ease((abs(pin.location.x-px)-ball_r-bevel)/.24)
        pin.location.z=top+(pz-contact)*influence-.26
        pin.keyframe_insert('location',frame=f)
    t=f/30
    play.location=(px,-.48,pz)
    play.rotation_euler=(1.02+.075*sin(3.8*t),.33*sin(px*3.92+2.36*t-.38),.87+.47*sin(2.35*t-.6))
    play.keyframe_insert('location',frame=f)
    play.keyframe_insert('rotation_euler',frame=f)
    if f<=48:
        t=(f-1)/47
        cam.location=(px+1.66-.72*t,-2.62-.119*t,1.025+.26*t)
        target=Vector((px+.24-.17*t,-.48,.439+.051*t))
        focus=play.location-cam.location
        camdata.dof.focus_distance=focus.length
        camdata.dof.aperture_fstop=1.45
        camdata.lens=54
    else:
        t=(f-49)/131
        k=1-(1-t)**2.4
        a=.568*(1-k)+.026*k
        radius=15.25-6.49*ease(t*.99+.066)
        cam.location=(radius*sin(a),.44-radius*cos(a),3.48+1.35*sin(pi*k)-.72*k)
        target=Vector((.12*(1-k),.44,1.79+.74*k))
        camdata.dof.focus_distance=(target-cam.location).length-.45*(1-k)
        camdata.dof.aperture_fstop=.32+.91*k
        camdata.lens=48
    camdata.keyframe_insert('lens',frame=f)
    cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.keyframe_insert('location',frame=f)
    cam.keyframe_insert('rotation_euler',frame=f)
    for prop in ['focus_distance','aperture_fstop']:
        camdata.dof.keyframe_insert(prop,frame=f)
assert len(list((root/'assets/ui').glob('ui????.png')))==s.frame_end
s.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(out/'帧记-随波.blend'),relative_remap=True)
