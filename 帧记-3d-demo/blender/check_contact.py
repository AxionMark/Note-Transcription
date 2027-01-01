import bpy
from mathutils.bvhtree import BVHTree
from statistics import mean
s=bpy.context.scene
play=s.objects['Amber scrubber']
band=s.objects['Index band']
pins=[o for o in s.objects if o.name.startswith('Wave pin')]
assert len(pins)==69
def worldmesh(o):
    mesh=o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return BVHTree.FromPolygons([o.matrix_world@v.co for v in mesh.vertices],[p.vertices[:] for p in mesh.polygons])
errors=[]
clash=[]
for f in range(1,181):
    s.frame_set(f)
    ball=worldmesh(play)
    hoop=worldmesh(band)
    near=[worldmesh(pin) for pin in pins if abs(pin.location.x-play.location.x)<.16]
    p=min((tree.find_nearest(play.location)[0] for tree in near),key=lambda p:(p-play.location).length)
    errors.append(ball.find_nearest(p)[-1])
    if any(tree.overlap(hoop) or tree.overlap(ball) for tree in near):
        clash.append(f)
print('mesh gap (mean, max, max in diameters)',mean(errors),max(errors),max(errors)/.238)
print('intersections',clash)
assert max(errors)<.0006 and not clash
