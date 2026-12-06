"""Experimental 02b: discrete sweep, bounded evaluation, diagnostic and exact Boolean."""
import hashlib,json,math
from . import mesh
from ..protocol import BridgeError
from ..revision import MODIFIER_TYPES, evaluation_revision

# Evaluated-geometry growth budget (estimated output elements) and exact-Boolean input budget per operand.
# The Boolean figures come from measured exact-solver time (about 7 s for 32k-face operands on one thread).
EVALUATION_GROWTH=4_194_304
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

def _preflight(obj):
    # Bound growth before asking Blender to evaluate any admitted modifier.
    mesh._bounds(obj.data)
    if obj.data.shape_keys or len(obj.constraints) or obj.animation_data:
        mesh._fail("Animated/constrained/shape-key evaluation unsupported.")
    active = [modifier for modifier in obj.modifiers if modifier.show_viewport]
    if any(mod.type not in MODIFIER_TYPES or (mod.type == "SOLIDIFY" and mod.solidify_mode != "EXTRUDE")
           for mod in active):
        # Keep the historical error for inputs already refused by the previous evaluator.
        mesh._fail("Only base meshes or one simple Solidify modifier supported.")
    if len(active) > 4:
        raise BridgeError("GEOMETRY_REJECTED", "Modifier stack is outside the evaluation allowlist.", status=409)
    base = obj.data
    if len(active) == 1 and active[0].type == "SOLIDIFY" and active[0].solidify_mode == "EXTRUDE":
        if len(base.vertices) > 1_200_000 or len(base.edges) > 3_600_000 or len(base.polygons) > 1_200_000:
            mesh._fail("Solidify input exceeds budget.")
        return

    growth = max(len(base.vertices), len(base.edges), len(base.loops), 1)
    for modifier in active:
        if modifier.type == "MIRROR":
            growth *= 2 ** sum(modifier.use_axis)
        elif modifier.type == "SUBSURF":
            # Limit-surface evaluation is superlinear around high-valence poles (a UV sphere with 64k corners took about 6 s,
            # one with 400k corners about 150 s, measured), so it keeps a much smaller budget than plain subdivision.
            if modifier.levels > 6 or modifier.use_limit_surface and len(base.loops) > 32_768:
                raise BridgeError("BUDGET_EXCEEDED", "Subdivision exceeds evaluation budget.", status=409)
            growth *= 4 ** modifier.levels
        elif modifier.type == "SOLIDIFY":
            growth *= 8
        elif modifier.type == "BEVEL":
            growth *= 8 * (modifier.segments + 1) ** 2
        if growth > EVALUATION_GROWTH:
            raise BridgeError("BUDGET_EXCEEDED", "Estimated modifier growth exceeds evaluation budget.", status=409)


def _evaluated(obj):
    _preflight(obj)
    bpy = mesh._bpy()
    bpy.context.view_layer.update()
    own, revision = evaluation_revision(obj, bpy.context.scene)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = evaluated.to_mesh()
    if data is None:
        mesh._fail("Evaluation yielded no mesh.")
    return evaluated, data, own, revision


def _revision(obj,d):
    return hashlib.sha256(json.dumps([mesh._snapshot(d)[0],[list(r) for r in obj.matrix_world]],allow_nan=False).encode()).hexdigest()

def evaluate_mesh(a,c):
    obj=mesh._source(a['name']); e,d,own,evaluation=_evaluated(obj)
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
    if a["evaluated"]:
        evaluated, data, own, evaluation = _evaluated(obj)
        revisions = dict(object_revision=own, evaluation_revision=evaluation)
    try:
        return dict(name=obj.name, revision=_revision(obj, data),
                    revision_kind="evaluated_mesh_world_bound_v1" if evaluated else "base_mesh_world_bound_v1",
                    geometry="evaluated_mesh" if evaluated else "base_mesh",
                    coordinate_space="object_local", **revisions, **_diagnostic(data))
    finally:
        if evaluated is not None:
            evaluated.to_mesh_clear()


def boolean(a,c):
    bpy=mesh._bpy(); src=mesh._source(a['name']); cutter=mesh._source(a['operand_name']); mesh._name_available(a['new_name']); bpy.context.view_layer.update()
    for obj,key in ((src,'expected_revision'),(cutter,'operand_revision')):
        if len(obj.modifiers) or obj.data.shape_keys or len(obj.constraints) or obj.animation_data or len(obj.vertex_groups): mesh._fail('Boolean requires static base meshes without modifiers.')
        if len(obj.data.polygons)>BOOLEAN_FACES or len(obj.data.vertices)>BOOLEAN_VERTICES: mesh._fail('Boolean input exceeds experimental budget.')
        if abs(obj.matrix_world.determinant())<1e-9: mesh._fail('Singular object transform.')
        if _revision(obj,obj.data)!=a[key]: mesh._fail('Stale geometry/transform revision.',409)
        if not _diagnostic(obj.data)['closed_oriented']: mesh._fail('Boolean requires closed oriented topology.')
    tmp=None; data=None
    try:
        tmp=bpy.data.objects.new('Bridge Boolean Temporary',src.data); bpy.context.scene.collection.objects.link(tmp);tmp.matrix_world=src.matrix_world.copy()
        mod=tmp.modifiers.new('Bridge Exact','BOOLEAN');mod.operation=a['operation'].upper();mod.solver='EXACT';mod.object=cutter
        bpy.context.view_layer.update(); data=bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        mesh._check_geometry(data)
        if not _diagnostic(data)['closed_oriented']: mesh._fail('Boolean result is not closed and oriented.')
        return mesh._publish(data,a['new_name'],src)
    finally:
        if tmp is not None: bpy.data.objects.remove(tmp,do_unlink=True)
        if data is not None and data.users==0: bpy.data.meshes.remove(data)
