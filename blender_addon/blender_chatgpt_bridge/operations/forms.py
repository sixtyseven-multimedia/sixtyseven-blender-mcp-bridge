"""Experimental 02b: discrete sweep, bounded evaluation, diagnostic and exact Boolean."""
import hashlib,json,math
from . import mesh
from ..protocol import BridgeError
from ..geometry_common import evaluated_mesh

# The Boolean figures come from measured exact-solver time (about 7 s for 32k-face operands on one thread).
BOOLEAN_FACES=40_000
BOOLEAN_VERTICES=80_000

def sweep_custom_profile(a,c):
    from mathutils import Vector
    from .curves import loft_geometry
    path=[Vector(p) for p in a['path']]; segments=[q-p for p,q in zip(path,path[1:])]
    if any(s.length<1e-7 for s in segments): mesh._fail('Zero path segment.')
    segments=[s.normalized() for s in segments]; tangents=[segments[0]]
    for p,q in zip(segments,segments[1:]):
        if p.dot(q)<-.999: mesh._fail('Path reversal unsupported.')
        tangents.append((p+q).normalized())
    tangents.append(segments[-1]); t=tangents[0]; up=Vector(a['up']); u=up-t*up.dot(t)
    if u.length<1e-7: mesh._fail('Initial up parallel to path.')
    u.normalize(); rows=[]
    for p,new in zip(path,tangents):
        if t.dot(new)<-.999: mesh._fail('Frame reversal unsupported.')
        u=t.rotation_difference(new)@u; u=(u-new*u.dot(new)).normalized(); v=new.cross(u);t=new
        rows.append([list(p+x*u+y*v) for x,y in a['profile']])
    vertices,faces=loft_geometry(rows,a['closed_profile']); n=len(a['profile'])
    if a['caps']: faces.extend([list(range(n-1,-1,-1)),list(range(len(vertices)-n,len(vertices)))])
    return mesh.create_mesh(dict(name=a['name'],vertices=vertices,faces=faces,edges=[],location=a['location'],shading='smooth'),c)

def _revision(obj,d):
    return hashlib.sha256(json.dumps([mesh._snapshot(d)[0],[list(r) for r in obj.matrix_world]],allow_nan=False).encode()).hexdigest()

def evaluate_mesh(a,c):
    obj=mesh._source(a['name']); e,d,own,evaluation=evaluated_mesh(obj)
    try:
        _,v,ed,f,s=mesh._snapshot(d); values={'vertices':v,'edges':ed,'faces':f}[a['domain']]; start=a['offset']
        if start>len(values): mesh._fail('Offset exceeds element count.')
        end=min(start+a['limit'],len(values))
        return dict(name=obj.name,revision=_revision(obj,d),revision_kind="evaluated_mesh_world_bound_v1",object_revision=own,evaluation_revision=evaluation,geometry='evaluated_mesh',coordinate_space='object_local',counts=dict(vertices=len(v),edges=len(ed),faces=len(f)),domain=a['domain'],offset=start,next_offset=end if end<len(values) else None,elements=[dict(index=i,value=values[i]) for i in range(start,end)])
    finally: e.to_mesh_clear()

def _diagnostic(d):
    import bmesh
    mesh._bounds(d); b=bmesh.new()
    try:
        b.from_mesh(d)
        boundary=sum(x.is_boundary for x in b.edges); wire=sum(x.is_wire for x in b.edges); nonmanifold=sum(not x.is_manifold for x in b.edges); inconsistent=sum(x.is_manifold and not x.is_contiguous for x in b.edges); degenerate=sum(x.calc_area()<=1e-12 for x in b.faces); zero=sum(x.calc_length()<=1e-9 for x in b.edges); isolated=sum(not x.link_edges for x in b.verts)
        closed=bool(len(b.faces)) and not(nonmanifold or inconsistent or degenerate or zero or isolated)
        return dict(counts=dict(vertices=len(b.verts),edges=len(b.edges),faces=len(b.faces)),boundary_edges=boundary,wire_edges=wire,nonmanifold_edges=nonmanifold,inconsistent_edges=inconsistent,degenerate_faces=degenerate,zero_length_edges=zero,isolated_vertices=isolated,closed_oriented=closed,surface_area=sum(x.calc_area() for x in b.faces),signed_volume=b.calc_volume(signed=True) if closed else None,self_intersections_checked=False)
    finally: b.free()

def analyze_geometry(a,c):
    obj = mesh._source(a["name"])
    mesh._bpy().context.view_layer.update()
    evaluated = None
    data = obj.data
    revisions = {}
    checks = a.get("checks")
    if checks:
        from .geometry_checks import analyze_checks, check_mesh_budget
        check_mesh_budget(data)
    if a["evaluated"]:
        evaluated, data, own, evaluation = evaluated_mesh(obj)
        revisions = dict(object_revision=own, evaluation_revision=evaluation)
    try:
        if checks and evaluated is not None:
            check_mesh_budget(data)
        result = dict(name=obj.name, revision=_revision(obj, data),
                    revision_kind="evaluated_mesh_world_bound_v1" if evaluated else "base_mesh_world_bound_v1",
                    geometry="evaluated_mesh" if evaluated else "base_mesh",
                    coordinate_space="object_local", **revisions, **_diagnostic(data))
        if checks:
            from ..revision import mesh_revision
            result["mesh_revision"] = mesh_revision(data)
            result["findings"] = analyze_checks(data, checks, result["mesh_revision"])
            result["self_intersections_checked"] = any(check["type"] == "self_intersections" for check in checks)
        return result
    finally:
        if evaluated is not None:
            evaluated.to_mesh_clear()


def boolean(a,c):
    bpy=mesh._bpy(); src=mesh._source(a['name']); cutter=mesh._source(a['operand_name']); mesh._name_available(a['new_name']); bpy.context.view_layer.update()
    for obj,key in ((src,'expected_revision'),(cutter,'operand_revision')):
        if len(obj.modifiers) or obj.data.shape_keys or len(obj.constraints) or obj.animation_data or len(obj.vertex_groups): mesh._fail('Boolean requires static base meshes without modifiers. Place animation on an Empty carrier.')
        if len(obj.data.polygons)>BOOLEAN_FACES or len(obj.data.vertices)>BOOLEAN_VERTICES: mesh._fail('Boolean input exceeds experimental budget.')
        if abs(obj.matrix_world.determinant())<1e-9: mesh._fail('Singular object transform.')
        if _revision(obj,obj.data)!=a[key]: mesh._fail('Stale geometry/transform revision.',409)
        if not _diagnostic(obj.data)['closed_oriented']: mesh._fail('Boolean requires closed oriented topology.')
    tmp=None; data=None
    try:
        tmp=bpy.data.objects.new('Bridge Boolean Temporary',src.data); bpy.context.scene.collection.objects.link(tmp);tmp.matrix_world=src.matrix_world.copy()
        mod=tmp.modifiers.new('Bridge Exact','BOOLEAN');mod.operation=a['operation'].upper();mod.solver=a.get('solver', 'EXACT');mod.object=cutter
        bpy.context.view_layer.update(); data=bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        mesh._check_geometry(data)
        if not _diagnostic(data)['closed_oriented']: mesh._fail('Boolean result is not closed and oriented.')
        return mesh._publish(data,a['new_name'],src)
    finally:
        if tmp is not None: bpy.data.objects.remove(tmp,do_unlink=True)
        if data is not None and data.users==0: bpy.data.meshes.remove(data)
