"""Single-spline variants, native circular sweep and explicit ruled loft."""
import hashlib
import json
from . import mesh
from ..protocol import BridgeError

def _source(name):
    bpy=mesh._bpy(); obj=bpy.context.scene.objects.get(name)
    if obj is None: raise BridgeError('OBJECT_NOT_FOUND','Curve not found.',409)
    if obj.type!='CURVE': raise BridgeError('INVALID_OBJECT_TYPE','Expected legacy curve.',409)
    if bpy.context.mode!='OBJECT': mesh._fail('Object Mode required.',409)
    if len(obj.data.splines)!=1 or obj.data.dimensions!='3D' or len(obj.modifiers) or obj.data.shape_keys or obj.data.bevel_object or obj.data.taper_object or obj.data.extrude or obj.data.offset or obj.data.bevel_mode!='ROUND': mesh._fail('Only single 3D spline without modifiers, shape keys, external profile or taper supported.')
    return obj

def _summary(obj):
    d=obj.data; s=d.splines[0]; kind=s.type.lower(); points=[]
    if kind not in {'bezier','poly','nurbs'}: mesh._fail('Unsupported spline type.')
    for p in (s.bezier_points if kind=='bezier' else s.points):
        row=dict(co=list(p.co)[:3],radius=p.radius,tilt=p.tilt)
        if kind=='bezier': row.update(handle_left=list(p.handle_left),handle_right=list(p.handle_right),handle_left_type=p.handle_left_type,handle_right_type=p.handle_right_type)
        if kind=='nurbs': row['weight']=p.co[3]
        points.append(row)
    if not 2<=len(points)<=1024: mesh._fail('Unsupported point count.')
    value=dict(kind=kind,points=points,cyclic=s.use_cyclic_u,resolution=d.resolution_u,render_resolution=d.render_resolution_u,spline_resolution=s.resolution_u,radius_interpolation=s.radius_interpolation,tilt_interpolation=s.tilt_interpolation,order=s.order_u,endpoint=s.use_endpoint_u,bezier=s.use_bezier_u,bevel_depth=d.bevel_depth,bevel_resolution=d.bevel_resolution,caps=d.use_fill_caps,twist_mode=d.twist_mode,twist_smooth=d.twist_smooth,matrix_world=[list(r) for r in obj.matrix_world])
    rev=hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return dict(name=obj.name,revision=rev,**value)

def get_curve(a,c): return _summary(_source(a['name']))
def _checked(a):
    obj=_source(a['name']); mesh._name_available(a['new_name'])
    if _summary(obj)['revision']!=a['expected_revision']: mesh._fail('Stale curve revision.',409)
    return obj

def _publish(d,name,source=None,location=None):
    bpy=mesh._bpy(); obj=None
    try:
        obj=bpy.data.objects.new(name,d)
        if obj.name!=name: mesh._fail('Name changed.')
        bpy.context.scene.collection.objects.link(obj)
        if source is not None: obj.matrix_world=source.matrix_world.copy()
        else: obj.location=location
        bpy.context.view_layer.update()
        return _summary(obj)
    except Exception:
        if obj is not None: bpy.data.objects.remove(obj,do_unlink=True)
        raise

def _populate(d,a):
    d.dimensions='3D'; d.resolution_u=a['resolution']; d.render_resolution_u=a['resolution']; d.twist_mode='MINIMUM'
    s=d.splines.new(a['kind'].upper()); s.resolution_u=a['resolution']; s.use_cyclic_u=a['cyclic']
    pts=s.bezier_points if a['kind']=='bezier' else s.points; pts.add(len(a['points'])-1)
    for p,row in zip(pts,a['points']):
        p.co=row['co'] if a['kind']=='bezier' else [*row['co'],row.get('weight',1)]
        p.radius=row['radius']; p.tilt=row['tilt']
    if a['kind']=='bezier':
        for p in pts: p.handle_left_type='AUTO'; p.handle_right_type='AUTO'
    if a['kind']=='nurbs': s.order_u=min(4,len(pts)); s.use_endpoint_u=not a['cyclic']

def _create(a,source=None):
    bpy=mesh._bpy(); name=a.get('new_name',a['name']); mesh._name_available(name)
    if bpy.context.mode!='OBJECT': mesh._fail('Object Mode required.',409)
    d=bpy.data.curves.new(name+'Curve','CURVE')
    try:
        _populate(d,a)
        if source is not None:
            d.bevel_depth=source.data.bevel_depth; d.bevel_resolution=source.data.bevel_resolution; d.use_fill_caps=source.data.use_fill_caps
            for mat in source.data.materials: d.materials.append(mat)
        return _publish(d,name,source,a.get('location'))
    except Exception:
        if d.users==0: bpy.data.curves.remove(d)
        raise

def create_curve(a,c): return _create(a)
def edit_curve(a,c): return _create(a,_checked(a))
def sweep_profile(a,c):
    bpy=mesh._bpy(); source=_checked(a); d=source.data.copy(); d.use_fake_user=False
    try:
        d.bevel_depth=a['radius']; d.bevel_resolution=a['bevel_resolution']; d.use_fill_caps=a['caps']; d.twist_mode='MINIMUM'
        return _publish(d,a['new_name'],source)
    except Exception:
        if d.users==0: bpy.data.curves.remove(d)
        raise

def loft_geometry(profiles,closed):
    n=len(profiles[0]); vertices=[p for row in profiles for p in row]
    faces=[[i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j] for i in range(len(profiles)-1) for j in range(n if closed else n-1)]
    return vertices,faces

def loft_profiles(a,c):
    v,f=loft_geometry(a['profiles'],a['closed']); return mesh.create_mesh(dict(name=a['name'],vertices=v,faces=f,edges=[],location=a['location'],shading=a['shading']),c)

def convert_to_mesh(a,c):
    bpy=mesh._bpy(); source=_checked(a)
    # Bound native evaluation before allocating mesh: conservative upper bound.
    if len(_summary(source)['points'])*max(1, source.data.resolution_u, source.data.splines[0].resolution_u, source.data.render_resolution_u)*(4*source.data.bevel_resolution+8)>262144: mesh._fail('Curve exceeds conversion budget.')
    if source.data.bevel_depth<=0: mesh._fail('Conversion requires a swept curve.')
    evaluated=source.evaluated_get(bpy.context.evaluated_depsgraph_get()); d=bpy.data.meshes.new_from_object(evaluated)
    try:
        mesh._check_geometry(d); return mesh._publish(d,a['new_name'],source)
    except Exception:
        if d.users==0: bpy.data.meshes.remove(d)
        raise
