"""Isolated Blender runtime tests; analytic geometric witnesses and cleanup checks."""
import sys,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'blender_addon'))
import bpy
assert bpy.app.background and not bpy.data.filepath
from blender_chatgpt_bridge.dispatcher import dispatch,BridgeContext
from blender_chatgpt_bridge.protocol import BridgeError
C=BridgeContext()
def call(op,**a):return dispatch(op,a,C)
def inv():return tuple(set(x.name for x in getattr(bpy.data,k)) for k in ('objects','meshes','curves'))
def reject(op,**a):
 before=inv()
 try:call(op,**a)
 except BridgeError:pass
 else:raise AssertionError('Unexpected acceptance '+op)
 assert inv()==before,'Leaked data'
def close(x,y):assert math.isclose(x,y,rel_tol=1e-5,abs_tol=1e-5),(x,y)
p=dict(name='Rect Sweep',path=[[0,0,0],[0,0,2]],profile=[[-1,-.5],[1,-.5],[1,.5],[-1,.5]],up=[1,0,0],caps=True)
s=call('sweep_custom_profile',**p);assert s['counts']==dict(vertices=8,edges=12,faces=6)
d=call('analyze_geometry',name=p['name']);assert d['closed_oriented'];close(abs(d['signed_volume']),4)
reject('sweep_custom_profile',**{**p,'name':'Bad Up','up':[0,0,1]})
reject('sweep_custom_profile',**{**p,'name':'Reversal','path':[[0,0,0],[0,0,2],[0,0,0]]})
for name,x in [('Boolean A',0),('Boolean B',1)]:call('create_primitive',name=name,primitive_type='cube',location=[x,0,0])
a=call('analyze_geometry',name='Boolean A');b=call('analyze_geometry',name='Boolean B');close(abs(a['signed_volume']),8)
args=dict(name='Boolean A',operand_name='Boolean B',expected_revision=a['revision'],operand_revision=b['revision'])
for op,volume in [('union',12),('difference',4),('intersect',4)]:
 r=call('boolean',**args,new_name='Result '+op,operation=op);d=call('analyze_geometry',name=r['name']);assert d['closed_oriented'];close(abs(d['signed_volume']),volume)
 assert call('analyze_geometry',name='Boolean A')['revision']==a['revision'];assert call('analyze_geometry',name='Boolean B')['revision']==b['revision']
 assert not any(x.name.startswith('Bridge Boolean Temporary') for x in bpy.data.objects)
reject('boolean',**{**args,'expected_revision':'0'*64},new_name='Stale',operation='union')
call('set_transform',name='Boolean B',location=[5,0,0]);reject('boolean',**args,new_name='Moved',operation='union')
args['operand_revision']=call('analyze_geometry',name='Boolean B')['revision'];reject('boolean',**args,new_name='Empty',operation='intersect')
call('create_mesh',name='Open Plane',vertices=[[0,0,0],[1,0,0],[1,1,0],[0,1,0]],faces=[[0,1,2,3]])
d=call('analyze_geometry',name='Open Plane');assert d['boundary_edges']==4 and d['signed_volume'] is None
call('add_modifier',object_name='Open Plane',modifier_type='solidify',thickness=.2)
base=call('get_mesh',name='Open Plane');before=inv();e=call('evaluate_mesh',name='Open Plane',limit=2);assert e['counts']['vertices']==8 and e['next_offset']==2;assert inv()==before
assert call('analyze_geometry',name='Open Plane',evaluated=True)['closed_oriented'];assert call('get_mesh',name='Open Plane')['revision']==base['revision']
plane = bpy.data.objects['Open Plane']
stack_before = tuple(mod.as_pointer() for mod in plane.modifiers)
reject('add_modifier', object_name=plane.name, modifier_type='mirror',
       mirror_object_name='Missing Mirror Target')
assert tuple(mod.as_pointer() for mod in plane.modifiers) == stack_before
mirror = call('add_modifier', object_name=plane.name, modifier_type='mirror',
              mirror_object_name='Boolean A')
assert plane.modifiers[mirror['name']].mirror_object == bpy.data.objects['Boolean A']
print('PASS: custom sweep volume, Boolean analytic volumes, stale revisions, empty rejection, evaluated Solidify, diagnostics, cleanup')

# H8.0: Bounded Bevel+Mirror and the distinction between stack and operand state.
from blender_chatgpt_bridge.revision import require_evaluation_revision, tag_revision
name = 'H8 Revision Witness'
call('create_primitive', name=name, primitive_type='cube', location=[2, 0, 0])
witness = bpy.data.objects[name]
scene = bpy.context.scene
anchor = bpy.data.objects.new('H8 Mirror Anchor', None)
other = bpy.data.objects.new('H8 Mirror Equivalent', None)
parent = bpy.data.objects.new('H8 Mirror Parent', None)
for obj in (anchor, other, parent):
    scene.collection.objects.link(obj)
call('add_modifier', object_name=name, modifier_type='mirror', mirror_object_name=anchor.name)
call('add_modifier', object_name=name, modifier_type='bevel', width=0.06, segments=3)
before = call('evaluate_mesh', name=name)
assert before['counts']['vertices'] > 16
assert call('analyze_geometry', name=name, evaluated=True)['closed_oriented']
anchor.location.x = 0.25
moved = call('evaluate_mesh', name=name)
assert moved['evaluation_revision'] != before['evaluation_revision']
assert moved['object_revision'] == before['object_revision']
try:
    require_evaluation_revision(witness, scene, before['evaluation_revision'])
except BridgeError as exc:
    assert exc.code == 'REVISION_CONFLICT'
else:
    raise AssertionError('Stale evaluation revision was accepted')
assert call('evaluate_mesh', name=name)['evaluation_revision'] == moved['evaluation_revision']
anchor.parent = parent
parent.location.y = 0.2
parent.location.x = 0.25
inherited = call('evaluate_mesh', name=name)
assert inherited['evaluation_revision'] != moved['evaluation_revision']
assert inherited['object_revision'] == moved['object_revision']
other.matrix_world = anchor.matrix_world.copy()
witness.modifiers[0].mirror_object = other
swapped = call('evaluate_mesh', name=name)
assert swapped['evaluation_revision'] != inherited['evaluation_revision']
assert swapped['object_revision'] == inherited['object_revision']
scene.collection.objects.unlink(other)
reject('evaluate_mesh', name=name)
before_tags = tag_revision(witness.data)
base_before = call('get_mesh', name=name)
tag = witness.data.attributes.new('mcp_tag_witness', 'BOOLEAN', 'POINT')
tag.data[0].value = True
base_after = call('get_mesh', name=name)
assert tag_revision(witness.data) != before_tags
assert base_after['mesh_revision'] == base_before['mesh_revision']
attr = witness.data.attributes.new('h8_witness', 'FLOAT', 'POINT')
attr.data[0].value = 1.0
base_changed = call('get_mesh', name=name)
assert base_changed['mesh_revision'] != base_after['mesh_revision']
assert base_changed['revision'] == base_after['revision']
print('PASS: H8.0 Bevel+Mirror, direct/parent motion, operand identity, revision guard, attribute/tag separation')

# A6 B1: the authored curve controls evaluated geometry even when scalar settings stay fixed.
profile_name = 'A6 Custom Bevel'
call('create_primitive', name=profile_name, primitive_type='cube')
profile_obj = bpy.data.objects[profile_name]
call('add_modifier', object_name=profile_name, modifier_type='bevel', width=0.15, segments=6)
bevel = profile_obj.modifiers[0]
bevel.profile_type = 'CUSTOM'
profile = bevel.custom_profile
profile.update()
profile_before = call('evaluate_mesh', name=profile_name)
profile_base = call('get_mesh', name=profile_name)['mesh_revision']
point = profile.points.add(0.35, 0.75)
point.handle_type_1 = 'VECTOR'
point.handle_type_2 = 'VECTOR'
profile.update()
profile_obj.update_tag()
profile_after = call('evaluate_mesh', name=profile_name)
assert profile_after['revision'] != profile_before['revision'], 'Fixture must change evaluated geometry'
assert profile_after['object_revision'] != profile_before['object_revision'], 'Profile points must affect object revision'
assert profile_after['evaluation_revision'] != profile_before['evaluation_revision']
assert call('get_mesh', name=profile_name)['mesh_revision'] == profile_base
assert call('analyze_geometry', name=profile_name, evaluated=True)['evaluation_revision'] == profile_after['evaluation_revision']

try:
    require_evaluation_revision(profile_obj, scene, profile_before['evaluation_revision'])
except BridgeError as exc:
    assert exc.code == 'REVISION_CONFLICT'
else:
    raise AssertionError('Guard accepted the revision before the profile edit')

point.handle_type_1 = 'AUTO'
profile.update()
profile_obj.update_tag()
handles = call('evaluate_mesh', name=profile_name)
assert handles['object_revision'] != profile_after['object_revision']
assert handles['evaluation_revision'] != profile_after['evaluation_revision']
profile.use_sample_even_lengths = not profile.use_sample_even_lengths
profile.update()
profile_obj.update_tag()
sampling = call('evaluate_mesh', name=profile_name)
assert sampling['object_revision'] != handles['object_revision']
assert sampling['evaluation_revision'] != handles['evaluation_revision']
point.select = not point.select
assert call('evaluate_mesh', name=profile_name)['evaluation_revision'] == sampling['evaluation_revision']
profile.preset = 'STEPS'
profile.update()
profile_obj.update_tag()
preset = call('evaluate_mesh', name=profile_name)
assert preset['object_revision'] != sampling['object_revision']
bevel.show_viewport = False
hidden_preset = call('evaluate_mesh', name=profile_name)
assert hidden_preset['object_revision'] != preset['object_revision']
assert hidden_preset['evaluation_revision'] != preset['evaluation_revision']
bevel.show_viewport = True
assert call('evaluate_mesh', name=profile_name)['evaluation_revision'] == preset['evaluation_revision']

# Blender RNA does not expose these handle coordinates.
for handle_type in ('FREE', 'ALIGN'):
    for handle_field in ('handle_type_1', 'handle_type_2'):
        name = f'A6 Bevel {handle_type} {handle_field}'
        call('create_primitive', name=name, primitive_type='cube')
        obj = bpy.data.objects[name]
        read_paths = (('evaluate_mesh', {}), ('analyze_geometry', {'evaluated': True}))
        baseline = [call(operation, name=name, **kwargs) for operation, kwargs in read_paths]
        call('add_modifier', object_name=name, modifier_type='bevel', width=0.15, segments=6)
        modifier = obj.modifiers[0]
        modifier.profile_type = 'CUSTOM'
        custom = modifier.custom_profile
        point = custom.points.add(0.35, 0.75)
        setattr(point, handle_field, handle_type)
        custom.update()
        obj.update_tag()
        assert getattr(custom.points[1], handle_field) == handle_type
        base = call('get_mesh', name=name)['mesh_revision']
        before = inv()
        modifier.show_viewport = False
        assert modifier.show_render
        for (operation, kwargs), original in zip(read_paths, baseline):
            hidden = call(operation, name=name, **kwargs)
            assert hidden['revision'] == original['revision']
            assert hidden['counts'] == original['counts']
            assert hidden['object_revision'] != original['object_revision']
            assert hidden['evaluation_revision'] != original['evaluation_revision']
            assert call(operation, name=name, **kwargs) == hidden

        modifier.show_viewport = True
        for operation, kwargs in read_paths:
            try:
                call(operation, name=name, **kwargs)
            except BridgeError as exc:
                assert exc.code == 'GEOMETRY_REJECTED' and exc.status == 409
                assert 'FREE or ALIGN' in exc.message
            else:
                raise AssertionError(f'{operation} accepted {handle_type} in {handle_field}')
        assert inv() == before
        assert call('get_mesh', name=name)['mesh_revision'] == base

# A6 B2: viewport-disabled unsupported modifiers are inert for established read paths.
inert_name = 'A6 Disabled Decimate'
call('create_primitive', name=inert_name, primitive_type='cube')
inert_obj = bpy.data.objects[inert_name]
mesh_before = call('evaluate_mesh', name=inert_name)
analysis_before = call('analyze_geometry', name=inert_name, evaluated=True)
decimate = inert_obj.modifiers.new('Viewport Disabled Decimate', 'DECIMATE')
decimate.ratio = 0.5
decimate.show_viewport = False
assert decimate.show_render, 'Render visibility must not affect viewport evaluation'
mesh_after = call('evaluate_mesh', name=inert_name)
analysis_after = call('analyze_geometry', name=inert_name, evaluated=True)
for old, new in ((mesh_before, mesh_after), (analysis_before, analysis_after)):
    assert new['revision'] == old['revision']
    assert new['counts'] == old['counts']
    assert len(new['evaluation_revision']) == 64
decimate.show_viewport = True
for operation, kwargs in (('evaluate_mesh', {}), ('analyze_geometry', {'evaluated': True})):
    try:
        call(operation, name=inert_name, **kwargs)
    except BridgeError as exc:
        assert exc.code == 'VALIDATION_ERROR'
        assert exc.message == 'Only base meshes or one simple Solidify modifier supported.'
    else:
        raise AssertionError('Active unsupported modifier was accepted')
assert len(inert_obj.modifiers) == 1 and decimate.show_viewport and decimate.ratio == 0.5
decimate.show_viewport = False
inert_obj.shape_key_add(name="Basis")
try:
    call('analyze_geometry', name=inert_name, evaluated=True)
except BridgeError as exc:
    assert exc.code == 'VALIDATION_ERROR'
    assert exc.message == 'Animated/constrained/shape-key evaluation unsupported. Animate an Empty carrier instead.'
else:
    raise AssertionError('Shape-key evaluation was accepted')
print('PASS: custom Bevel profile revisions and disabled unsupported modifier compatibility')
